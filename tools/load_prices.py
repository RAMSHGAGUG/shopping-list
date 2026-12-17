#!/usr/bin/env python3
"""Load online-store prices of supermarket chains into Supabase (shop.prices).

Usage:  LOAD_KEY=... python3 tools/load_prices.py [sh] [rl]
The key is a private loader key (its SHA-256 is in shop.loader_keys); never commit it.
Sources are the chains' public price-transparency files:
  sh = Shufersal, store 413 "שופרסל ONLINE"   (prices.shufersal.co.il)
  rl = Rami Levy, store 039 "מרלוג אינטרנט"    (url.publishedprices.co.il, user RamiLevi)
Victory (laibcatalog.co.il) refused connections from outside Israel when tried.
"""
import gzip, html, io, zipfile, http.cookiejar, json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

API = 'https://gtsotzzypbznazefxjks.supabase.co/rest/v1/rpc/sl_load_prices'
PUB = 'sb_publishable__v6ZMYxDNO5pExsizkDVDw_m_Ma3Ubi'
jar = http.cookiejar.CookieJar()
web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def get(url, data=None):
    if data is not None:
        data = urllib.parse.urlencode(data).encode()
    with web.open(url, data, timeout=180) as r:
        return r.read()


def unpack(b):
    if b[:2] == b'PK':
        z = zipfile.ZipFile(io.BytesIO(b))
        return z.read(z.namelist()[0])
    return gzip.decompress(b)


def shufersal():
    page = get('https://prices.shufersal.co.il/FileObject/UpdateCategory?catID=2&storeId=413').decode()
    url = html.unescape(re.search(r'https://pricesprodpublic[^"]+', page).group(0))
    return unpack(get(url))


def rami_levy():
    b = 'https://url.publishedprices.co.il'
    tok = lambda p: re.search(r'name="csrftoken" (?:content|value)="([^"]+)"', p).group(1)
    t = tok(get(b + '/login').decode())
    get(b + '/login/user', {'username': 'RamiLevi', 'password': '', 'csrftoken': t, 'r': '', 'Submit': 'Sign in'})
    t = tok(get(b + '/file').decode())
    d = json.loads(get(b + '/file/json/dir', {'csrftoken': t, 'iDisplayLength': 100000,
                                              'sSearch': 'PriceFull7290058140886-039'}))
    name = sorted(x['fname'] for x in d['aaData'])[-1]
    return unpack(get(b + '/file/d/' + name))


def rows(xml):
    out = {}
    for it in ET.fromstring(xml.decode('utf-8-sig')).iter('Item'):
        f = {c.tag.lower(): (c.text or '').strip() for c in it}
        name = f.get('itemname') or f.get('itemnm') or ''
        code = f.get('itemcode', '')
        try:
            price = round(float(f.get('itemprice') or 0), 2)
        except ValueError:
            continue
        if not code or not name or price <= 0 or price > 5000 or 'בדיקה' in name:
            continue
        out[code] = [code, re.sub(r'\s+', ' ', name), price, f.get('bisweighted') == '1']
    return list(out.values())


def load(chain, rs, key):
    for i in range(0, len(rs), 3000):
        body = json.dumps({'p_key': key, 'p_chain': chain, 'p_rows': rs[i:i + 3000], 'p_first': i == 0}).encode()
        req = urllib.request.Request(API, body, {'apikey': PUB, 'Content-Type': 'application/json'})
        n = json.loads(urllib.request.urlopen(req, timeout=120).read())
        if n < 0:
            sys.exit('load refused: %s' % n)
    print(chain, len(rs), 'prices loaded')


if __name__ == '__main__':
    key = os.environ.get('LOAD_KEY') or sys.exit('set LOAD_KEY')
    src = {'sh': shufersal, 'rl': rami_levy}
    for c in sys.argv[1:] or src:
        load(c, rows(src[c]()), key)
    req = urllib.request.Request(API.replace('sl_load_prices', 'sl_price_refresh'), json.dumps({'p_key': key}).encode(),
                                 {'apikey': PUB, 'Content-Type': 'application/json'})
    print(json.loads(urllib.request.urlopen(req, timeout=120).read()), 'catalog products priced')
