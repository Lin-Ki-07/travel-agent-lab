export type PairFile = { format: 'travel-lab-pair-v1'; computerName: string; address: string; certificatePem: string; confirmedSha256: string; secret: string; expiresAt: number }
export function parsePairFile(text: string, now = Date.now()): PairFile {
 const invalid=()=>new Error('配对信息无效或已过期，请在电脑重新生成并扫码')
 if(text.length>24000) throw invalid()
 let value: PairFile
 try {value=JSON.parse(text) as PairFile} catch {throw invalid()}
 if(!value||typeof value!=='object'||Array.isArray(value))throw invalid()
 const keys=['format','computerName','address','certificatePem','confirmedSha256','secret','expiresAt']
 if(Object.keys(value).length!==keys.length||Object.keys(value).some(key=>!keys.includes(key)))throw invalid()
 if(value.format!=='travel-lab-pair-v1'||typeof value.computerName!=='string'||!value.computerName.trim()||value.computerName.length>80
 ||typeof value.address!=='string'||value.address.length>120||typeof value.certificatePem!=='string'||value.certificatePem.length>16384
 ||!/^-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----\s*$/.test(value.certificatePem)
 ||typeof value.confirmedSha256!=='string'||!/^[0-9a-f]{64}$/i.test(value.confirmedSha256)
 ||typeof value.secret!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(value.secret)
 ||!Number.isSafeInteger(value.expiresAt)||value.expiresAt<=now||value.expiresAt>now+180000) throw invalid()
 // Reject URLs and public hosts before native configuration or any network request.
 const match=/^https:\/\/(\d+\.\d+\.\d+\.\d+):([1-9]\d{0,4})\/?$/.exec(value.address)
 if(!match||Number(match[2])>65535)throw invalid()
 const parts=match[1].split('.')
 if(parts.some(part=>! /^(0|[1-9][0-9]{0,2})$/.test(part)||Number(part)>255))throw invalid()
 const [a,b]=parts.map(Number)
 if(!(a===127||a===10||a===172&&b>=16&&b<=31||a===192&&b===168))throw invalid()
 return value
}
