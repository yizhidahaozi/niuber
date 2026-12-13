# -*- coding: utf-8 -*-
import json
import re
import ssl
import html as H
import urllib.parse
import urllib.request

UA = 'Mozilla/5.0 (Linux; Android 12; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36'
HOSTS = ['https://huadys.cc', 'https://www.huadys.cc', 'http://huadys.cc']
CDN_FALLBACK = ['https://dfdf.tjacq.com', 'https://mkdscvxr3w34.sxtmo.com']

_ctx = ssl.create_default_context()
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE


def _get(url, ref=None, timeout=20):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Referer': ref or (HOSTS[0] + '/'),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
            b = r.read()
            t = b.decode('utf-8', 'ignore')
            if not re.search(r'<!DOCTYPE|<html|seo-media-card|article-videos', t, re.I):
                return ''
            if re.search(r'Just a moment|cf-browser-verification|人机验证', t) and 'seo-media-card' not in t:
                return ''
            return t
    except Exception:
        return ''


def _raw(url, ref=None, timeout=20):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Referer': ref or (HOSTS[0] + '/'),
        'Accept': '*/*',
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ctx) as r:
            return r.read().decode('utf-8', 'ignore')
    except Exception:
        return ''


def _esc(s):
    if s is None:
        s = ''
    t = re.sub(r'<[^>]*>', '', str(s))
    t = (t.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<')
          .replace('&gt;', '>').replace('&quot;', '"').replace('&#0?39;', "'"))
    t = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), t)
    return re.sub(r'\s+', ' ', t).strip()


def _page(path, ref=None):
    t = _get(HOSTS[0] + path, ref)
    if t:
        return t
    for h in HOSTS[1:]:
        t = _get(h + path, ref)
        if t:
            return t
    return ''


CARD_RE = re.compile(r'<article class="seo-media-card">(.*?)</article>', re.S)


def _cards(html_text):
    out = []
    if not html_text:
        return out
    for c in CARD_RE.findall(html_text):
        m = re.search(r'href="/video/([^"?#/]+)', c)
        if not m:
            continue
        vid = m.group(1)
        t = re.search(r'<h3><a[^>]*>(.*?)</a>', c, re.S)
        title = _esc(t.group(1)) if t else ''
        if not title:
            t2 = re.search(r'<a class="seo-card-cover"[^>]*title="([^"]*)"', c)
            title = _esc(t2.group(1)) if t2 else ''
        if not title:
            continue
        img = re.search(r'data-cover="([^"]+)"', c)
        dur = re.search(r'seo-duration">([^<]*)<', c)
        pm = re.search(r'<p><span>([^<]*)</span><i></i><span>([^<]*)</span>', c)
        parts = []
        if dur and _esc(dur.group(1)):
            parts.append(_esc(dur.group(1)))
        if pm and _esc(pm.group(1)):
            parts.append(_esc(pm.group(1)))
        if pm and _esc(pm.group(2)):
            parts.append(_esc(pm.group(2)))
        out.append({
            'vod_id': vid,
            'vod_name': title,
            'vod_pic': img.group(1) if img else '',
            'vod_remarks': ' · '.join(parts),
        })
    return out


def _max_page(html_text, cate):
    mx = 0
    for m in re.finditer(r'/category/' + re.escape(cate) + r'/(\d+)/', html_text or ''):
        try:
            mx = max(mx, int(m.group(1)))
        except Exception:
            pass
    return mx


def _list_path(cate, page, hot):
    p = '/category/' + cate + '/'
    if page > 1:
        p += str(page) + '/'
    if hot:
        p += '?sort=hot'
    return p


TAG_WALL_RE = re.compile(r'<a[^>]*class="itags"[^>]*href="/tag/([^"]+?)/"[^>]*>([^<]{1,40})<')


def _tag_wall(max_page=6):
    out, seen = [], set()
    pages, probe = [], _page('/tags/1/')
    if probe:
        pages = sorted(set(int(x) for x in re.findall(r'/tags/(\d+)/', probe)))
        pages = pages[:max_page] or [1]
    for p in pages:
        h = probe if p == 1 else _page('/tags/%d/' % p)
        if not h:
            continue
        for raw, name in TAG_WALL_RE.findall(h):
            n = _esc(name)
            if not n or n in seen:
                continue
            seen.add(n)
            out.append({'id': raw, 'name': n})
    return out


def _tag_cards(tag, page=1):
    p = '/tag/' + urllib.parse.quote(str(tag)) + '/'
    if page > 1:
        p += str(page) + '/'
    h = _page(p)
    mx = 0
    for m in re.finditer(r'/tag/[^/"]+/(\d+)/', h or ''):
        try:
            mx = max(mx, int(m.group(1)))
        except Exception:
            pass
    return _cards(h), mx


def _tree():
    h = _page('/')
    i = h.find('seo-category-tabs')
    j = h.find('</nav>', i)
    blk = h[i:j] if i >= 0 and j > i else ''
    groups = []
    for part in re.split(r'<details class="seo-category-menu">', blk)[1:]:
        g = re.search(r'<summary[^>]*>(.*?)<span', part, re.S)
        subs = re.findall(r'href="/category/(cate\d+)/"[^>]*>([^<]*)<', part)
        groups.append({
            'group': _esc(g.group(1)) if g else '分类',
            'subs': [{'id': a, 'name': _esc(b)} for a, b in subs],
        })
    return groups


def _detail(html_text, base):
    title = ''
    m = re.search(r'<h1>(.*?)</h1>', html_text, re.S)
    if m:
        title = _esc(m.group(1))
    if not title:
        m = re.search(r'property="og:title" content="([^"]*)"', html_text)
        title = _esc(m.group(1)) if m else ''
    pic = ''
    m = re.search(r'property="og:image" content="([^"]+)"', html_text)
    if m:
        pic = m.group(1)
    metas = []
    m = re.search(r'<div class="seo-detail-meta">(.*?)</div>', html_text, re.S)
    if m:
        metas = [_esc(x) for x in re.findall(r'<span>([^<]*)</span>', m.group(1)) if _esc(x)]
    tags = []
    for t in re.findall(r'href="/tag/[^"]+"[^>]*>([^<]{1,30})<', html_text):
        t = _esc(t)
        if t and t not in tags:
            tags.append(t)
    desc = ''
    m = re.search(r'<section class="seo-detail-description".*?<p>(.*?)</p>', html_text, re.S)
    if m:
        desc = re.sub(r'^简介[:：]\s*', '', _esc(m.group(1)))
    pm = re.search(r'<div id="article-videos"([^>]*)>', html_text)
    attrs = pm.group(1) if pm else ''
    pu = re.search(r'data-url="([^"]+)"', attrs)
    pc = re.search(r'data-cdnline="([^"]+)"', attrs)
    path = pu.group(1) if pu else ''
    cdns, names = [], []
    for m in re.finditer(r'\{"cdnLine":"([^"]+)","cdnName":"([^"]*)"', html_text):
        if m.group(1) not in cdns:
            cdns.append(m.group(1))
            names.append(_esc(m.group(2)) or ('线路%d' % (len(cdns))))
    if not cdns:
        if pc and pc.group(1):
            cdns.append(pc.group(1))
            names.append('播放线路01')
        for k, c in enumerate(CDN_FALLBACK):
            if c not in cdns:
                cdns.append(c)
                names.append('备用线路%d' % (k + 1))
    plays = []
    for i, c in enumerate(cdns):
        if not path:
            u = ''
        elif path.startswith('http'):
            u = path
        else:
            u = c.rstrip('/') + ('/' + path.lstrip('/'))
        plays.append([names[i] if i < len(names) else ('线路%d' % (i + 1)), u])
    rel = []
    ri = html_text.find('id="seo-related-content"')
    if ri > 0:
        rs = html_text.find('</section>', ri)
        rel = _cards(html_text[ri:rs if rs > 0 else len(html_text)])
    intro = []
    if metas:
        intro.append(' · '.join(metas))
    if tags:
        intro.append('标签：' + ' / '.join(tags))
    if desc:
        intro.append(desc)
    return {
        'title': title,
        'pic': pic,
        'metas': metas,
        'tags': tags,
        'desc': desc,
        'plays': plays,
        'related': rel,
        'content': '\n'.join(intro),
    }


class Spider(object):
    def __init__(self):
        self.tree = []
        self.host = HOSTS[0]

    def init(self, extend=''):
        return None

    def _ensure(self):
        if not self.tree:
            self.tree = _tree()

    def homeContent(self, filter=False):
        self._ensure()
        classes = [
            {'type_id': 'newUpdate', 'type_name': '🆕 最新更新'},
            {'type_id': 'cate3', 'type_name': '🔥 热门TOP'},
        ]
        filters = {}
        for i, g in enumerate(self.tree):
            tid = 'g%d' % i
            classes.append({'type_id': tid, 'type_name': g['group']})
            filters[tid] = [
                {'key': 'cate', 'name': '分类',
                 'value': [{'n': s['name'], 'v': s['id']} for s in g['subs']]},
                {'key': 'sort', 'name': '排序',
                 'value': [{'n': '最新', 'v': '0'}, {'n': '最热', 'v': '1'}]},
            ]
        filters['newUpdate'] = [{'key': 'sort', 'name': '排序',
                                 'value': [{'n': '最新', 'v': '0'}, {'n': '最热', 'v': '1'}]}]
        filters['cate3'] = filters['newUpdate']
        return {'class': classes, 'filters': filters}

    def homeVideoContent(self):
        items = _cards(_page('/category/newUpdate/'))
        return {'list': items[:30]}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        self._ensure()
        extend = extend or {}
        try:
            pg = int(pg)
        except Exception:
            pg = 1
        cate = tid
        if tid in ('newUpdate', 'cate3'):
            cate = tid
        elif re.match(r'^g\d+$', str(tid)):
            gi = int(str(tid)[1:])
            if 0 <= gi < len(self.tree):
                subs = self.tree[gi]['subs']
                want = str(extend.get('cate') or '')
                picked = None
                for s in subs:
                    if s['id'] == want:
                        picked = s
                        break
                cate = picked['id'] if picked else (subs[0]['id'] if subs else tid)
            else:
                cate = tid
        hot = str(extend.get('sort') or '0') == '1'
        html_text = _page(_list_path(cate, pg, hot))
        items = _cards(html_text)
        mx = _max_page(html_text, cate)
        pagecount = mx if mx else (9999 if len(items) >= 20 else pg)
        return {
            'list': items,
            'page': pg,
            'pagecount': pagecount,
            'limit': 20,
            'total': pagecount * 20,
        }

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, list) and ids else str(ids)
        vid = str(vid).strip()
        html_text = _get(self.host + '/video/' + vid + '/')
        if not html_text:
            return {'list': []}
        d = _detail(html_text, self.host)
        froms, urls = [], []
        for name, u in d['plays']:
            froms.append(name)
            if u:
                urls.append('正片$' + u)
            else:
                urls.append('正片$')
        out = {
            'vod_id': vid,
            'vod_name': d['title'],
            'vod_pic': d['pic'],
            'vod_content': d['content'],
            'vod_remarks': ' / '.join(d['metas'][:2]),
            'vod_play_from': '$$$'.join(froms) if froms else '线路01',
            'vod_play_url': '$$$'.join(urls) if urls else '正片$',
        }
        return {'list': [out]}

    def searchContent(self, key, quick=False, pg='1'):
        try:
            page = int(pg)
        except Exception:
            page = 1
        path = '/search/' + urllib.parse.quote(str(key)) + '/'
        if page > 1:
            path += str(page) + '/'
        items = _cards(_page(path))
        return {'list': items, 'page': page}

    def tagWall(self):
        return {'tags': _tag_wall()}

    def tagContent(self, tag, pg='1'):
        try:
            page = int(pg)
        except Exception:
            page = 1
        items, mx = _tag_cards(tag, page)
        pagecount = mx if mx else (9999 if len(items) >= 20 else page)
        return {
            'list': items,
            'page': page,
            'pagecount': pagecount,
            'limit': 20,
            'total': pagecount * 20,
        }

    def playerContent(self, flag, id, vipFlags=None):
        u = str(id or '').strip()
        if u and not u.startswith('http'):
            u = self.host + '/' + u.lstrip('/')
        return {
            'parse': 0,
            'playUrl': '',
            'url': u,
            'header': {'User-Agent': UA, 'Referer': self.host + '/'},
        }


if __name__ == '__main__':
    s = Spider()
    print(json.dumps(s.homeContent(False), ensure_ascii=False)[:300])
