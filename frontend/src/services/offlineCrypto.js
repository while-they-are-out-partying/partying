import { Encoder, decode } from 'cbor-x'
import nacl from 'tweetnacl'

const cborEncoder = new Encoder({
  useRecords: false,
  structuredClone: false,
  tagUint8Array: false,
})
const DB_NAME = 'ghost_paper_offline_db'
const DB_VERSION = 1
const STORE_PACKAGES = 'encrypted_packages'
const STORE_EVENTS = 'queued_events'
const STORE_META = 'center_material'

const textEncoder = new TextEncoder()
const textDecoder = new TextDecoder()

export function b64ToBytes(b64) {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

export function bytesToB64(bytes) {
  let bin = ''
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i])
  return btoa(bin)
}

export function b64uToBytes(b64u) {
  const pad = '='.repeat((4 - (b64u.length % 4)) % 4)
  const b64 = (b64u + pad).replace(/-/g, '+').replace(/_/g, '/')
  return b64ToBytes(b64)
}

export function bytesToHex(bytes) {
  return Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('')
}

function openOfflineDb() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, DB_VERSION)
    req.onupgradeneeded = (event) => {
      const db = event.target.result
      if (!db.objectStoreNames.contains(STORE_PACKAGES)) {
        db.createObjectStore(STORE_PACKAGES, { keyPath: 'paper_id' })
      }
      if (!db.objectStoreNames.contains(STORE_EVENTS)) {
        db.createObjectStore(STORE_EVENTS, { keyPath: 'event_uuid' })
      }
      if (!db.objectStoreNames.contains(STORE_META)) {
        db.createObjectStore(STORE_META, { keyPath: 'key' })
      }
    }
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error)
  })
}

async function idbPut(storeName, value) {
  const db = await openOfflineDb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite')
    tx.objectStore(storeName).put(value)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
}

async function idbGet(storeName, key) {
  const db = await openOfflineDb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly')
    const req = tx.objectStore(storeName).get(key)
    req.onsuccess = () => resolve(req.result || null)
    req.onerror = () => reject(req.error)
  })
}

async function idbGetAll(storeName) {
  const db = await openOfflineDb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readonly')
    const req = tx.objectStore(storeName).getAll()
    req.onsuccess = () => resolve(req.result || [])
    req.onerror = () => reject(req.error)
  })
}

async function idbDelete(storeName, key) {
  const db = await openOfflineDb()
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeName, 'readwrite')
    tx.objectStore(storeName).delete(key)
    tx.oncomplete = () => resolve()
    tx.onerror = () => reject(tx.error)
  })
}

export async function storeCenterOfflineBundle(bundle) {
  await idbPut(STORE_META, {
    key: 'center_auth_material',
    center: bundle.center,
    release_authority_public_key_b64: bundle.release_authority_public_key_b64,
    center_credential_secret_b64: bundle.center_credential_secret_b64,
    center_private_key_b64: bundle.center_private_key_b64,
    saved_at: new Date().toISOString(),
  })

  for (const pkg of bundle.assignments || []) {
    await idbPut(STORE_PACKAGES, {
      ...pkg,
      cached_at: new Date().toISOString(),
    })
  }
}

export async function getStoredPackages() {
  return idbGetAll(STORE_PACKAGES)
}

export async function getStoredCenterMaterial() {
  return idbGet(STORE_META, 'center_auth_material')
}

export async function getQueuedOfflineEvents() {
  return idbGetAll(STORE_EVENTS)
}

export async function removeQueuedOfflineEvent(eventUuid) {
  return idbDelete(STORE_EVENTS, eventUuid)
}

export async function queueSignedOfflineEvent({ paperId, releaseRequestId, eventType, metadata = {} }) {
  const mat = await getStoredCenterMaterial()
  if (!mat || !mat.center || !mat.center_private_key_b64) {
    throw new Error('Center offline signing key is not stored in IndexedDB. Download package first.')
  }
  const eventUuid = crypto.randomUUID ? crypto.randomUUID() : `ev-${Date.now()}-${Math.random().toString(16).slice(2)}`
  const clientTimestamp = new Date().toISOString()
  const canonicalMsg = `${eventUuid}|${mat.center.id}|${paperId}|${eventType}|${clientTimestamp}`
  const seed = b64ToBytes(mat.center_private_key_b64)
  const kp = nacl.sign.keyPair.fromSeed(seed)
  const sig = nacl.sign.detached(textEncoder.encode(canonicalMsg), kp.secretKey)

  const record = {
    event_uuid: eventUuid,
    paper_id: paperId,
    release_request_id: releaseRequestId || null,
    event_type: eventType,
    client_timestamp: clientTimestamp,
    signature_b64: bytesToB64(sig),
    metadata,
  }
  await idbPut(STORE_EVENTS, record)
  return record
}

export async function verifyAndDecryptOfflinePaper(pkg, compactTokenB64u) {
  const mat = await getStoredCenterMaterial()
  if (!mat) {
    throw new Error('Offline verification keys missing in IndexedDB. Pre-position package first.')
  }
  const rawToken = b64uToBytes(compactTokenB64u.trim())
  if (rawToken.length > 200) {
    throw new Error(`Compact token size (${rawToken.length} bytes) exceeds 200-byte maximum.`)
  }

  const decoded = decode(rawToken)
  if (!Array.isArray(decoded) || decoded.length !== 8) {
    throw new Error('Invalid compact CBOR release token structure.')
  }

  const [ver, pid, cid, rid, nbf, exp, km, sig] = decoded
  if (ver !== 1) throw new Error(`Unsupported token version: ${ver}`)
  if (pid !== pkg.paper_id) throw new Error('Compact token paper_id mismatch.')
  if (cid !== mat.center.id) throw new Error('Compact token center_id mismatch.')
  if (pkg.release_request_id && rid !== pkg.release_request_id) {
    throw new Error('Compact token release_request_id mismatch.')
  }

  const unsignedBytes = new Uint8Array(
    cborEncoder.encode([ver, pid, cid, rid, nbf, exp, new Uint8Array(km)])
  )
  const pubKey = b64ToBytes(mat.release_authority_public_key_b64)
  const sigOk = nacl.sign.detached.verify(unsignedBytes, new Uint8Array(sig), pubKey)
  if (!sigOk) {
    throw new Error('Compact release token Ed25519 signature verification failed.')
  }

  const nowEpoch = Math.floor(Date.now() / 1000)
  if (nowEpoch < nbf) {
    throw new Error('Token valid-from timestamp (nbf) has not been reached yet.')
  }
  if (nowEpoch > exp) {
    throw new Error('Compact release token has expired.')
  }

  // Unwrap paper AES-256-GCM key using HKDF-SHA256(center_credential_secret)
  const credBytes = b64ToBytes(mat.center_credential_secret_b64)
  const hkdfKey = await crypto.subtle.importKey('raw', credBytes, 'HKDF', false, ['deriveBits'])
  const saltBytes = textEncoder.encode(`p:${pid}|c:${cid}|r:${rid}`)
  const infoBytes = textEncoder.encode('ghostpaper-center-wrap-v1')
  const maskBits = await crypto.subtle.deriveBits(
    { name: 'HKDF', hash: 'SHA-256', salt: saltBytes, info: infoBytes },
    hkdfKey,
    256
  )
  const mask = new Uint8Array(maskBits)
  const wrapped = new Uint8Array(km)
  const paperKey = new Uint8Array(32)
  for (let i = 0; i < 32; i++) paperKey[i] = wrapped[i] ^ mask[i]

  // Decrypt AES-256-GCM payload
  const aesKey = await crypto.subtle.importKey('raw', paperKey, 'AES-GCM', false, ['decrypt'])
  const ctBytes = b64ToBytes(pkg.encrypted_payload_b64)
  const nonceBytes = b64ToBytes(pkg.payload_nonce_b64)
  const aadBytes = textEncoder.encode(`paper:${pid}`)

  const plaintextBuf = await crypto.subtle.decrypt(
    { name: 'AES-GCM', iv: nonceBytes, additionalData: aadBytes },
    aesKey,
    ctBytes
  )
  const plaintextBytes = new Uint8Array(plaintextBuf)

  // Verify SHA-256 integrity digest of decrypted payload
  const digestBuf = await crypto.subtle.digest('SHA-256', plaintextBytes)
  const digestHex = bytesToHex(new Uint8Array(digestBuf))
  if (digestHex !== pkg.payload_sha256) {
    throw new Error('Decrypted payload SHA-256 integrity verification failed.')
  }

  return {
    tokenBytes: rawToken.length,
    paper: JSON.parse(textDecoder.decode(plaintextBytes)),
  }
}
