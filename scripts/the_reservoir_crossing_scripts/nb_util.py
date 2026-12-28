import json, hashlib, hmac, struct, base64, zlib

with open('/working_dir/c_8e446862be05a9b6/user_uploaded_files/ttl=63d/user_uploaded/The_Reservoir_Crossing.txt', 'r') as f:
    DATA = json.load(f)

def decrypt_page(page_num, prev_answer):
    salt_hex = DATA['notebook']['salt']
    pages = DATA['notebook']['pages']
    page = pages[page_num - 1]
    assert page['number'] == page_num
    salt = bytes.fromhex(salt_hex)
    key = hashlib.sha256(prev_answer.encode('utf-8') + salt).digest()
    body = base64.b64decode(page['body'])
    
    keystream = bytearray()
    counter = 0
    while len(keystream) < len(body):
        msg = struct.pack('>HI', page_num, counter)
        keystream.extend(hmac.new(key, msg, hashlib.sha256).digest())
        counter += 1
        
    pt_compressed = bytes(b ^ k for b, k in zip(body, keystream))
    pt = zlib.decompress(pt_compressed)
    sha = hashlib.sha256(pt).hexdigest()
    assert sha == page['sha256'], f"SHA mismatch on page {page_num}: {sha} != {page['sha256']}"
    text = pt.decode('utf-8')
    with open(f'/working_dir/c_8e446862be05a9b6/page_{page_num}.json', 'w') as f:
        f.write(text)
    return text
