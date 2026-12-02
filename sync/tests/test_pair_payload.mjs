import assert from 'node:assert/strict'
import { parsePairFile } from '../../mobile/src/pairFile.ts'
const now=1700000000000
const valid={format:'travel-lab-pair-v1',computerName:'旅行电脑',address:'https://127.0.0.1:8443',certificatePem:'-----BEGIN CERTIFICATE-----\nYQ==\n-----END CERTIFICATE-----\n',confirmedSha256:'a'.repeat(64),secret:'a'.repeat(43),expiresAt:now+180000}
const parse=x=>parsePairFile(JSON.stringify(x),now)
assert.deepEqual(parse(valid),valid)
for(const x of [null,[],{}, {...valid,extra:true},{...valid,expiresAt:now},{...valid,expiresAt:now+180001},{...valid,secret:'short'},{...valid,certificatePem:'bad'},{...valid,confirmedSha256:'bad'}]) assert.throws(()=>parse(x))
for(const address of ['http://127.0.0.1:8443','https://example.com:8443','https://8.8.8.8:8443','https://127.0.0.1:8443/other','https://127.0.0.1:8443?secret=x','https://127.0.0.1:65536','https://0127.0.0.1:8443','https://192.168.1.256:8443','https://u@127.0.0.1:8443']) assert.throws(()=>parse({...valid,address}))
for(const address of ['https://10.0.0.2:8443','https://172.16.0.2:8443','https://192.168.1.2:8443'])assert.equal(parse({...valid,address}).address,address)
assert.throws(()=>parsePairFile('https://example.com',now))
assert.throws(()=>parsePairFile('x'.repeat(24001),now))
console.log('PASS: QR/file parsing, expiry, malformed input, private endpoint boundary')
