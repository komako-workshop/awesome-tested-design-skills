#!/usr/bin/env python3
"""Regenerate README.md / README.zh-CN.md from the live stringers.io design-Skill catalog.

Standard library only, deterministic, safe to run every day:

    python3 scripts/generate_readme.py

What it does on every run
  1. Opens the two public gallery pages and finds the catalog files they reference right now
     (catalog-zh.<hash>.js, catalog-en.<hash>.js, app.<hash>.js). Nothing about the catalog is typed in here.
  2. Reads SKILLS_BOOT (tested Skills + the excluded list) and PAIRS (with/without comparisons) from both
     catalogs, and checks that the gallery script still honours the deep links this file writes
     (#compare=<slug> opens the side-by-side comparison, #s=<slug> opens the detail view).
  3. Recomputes every number (tested / usable / worth installing / comparisons / excluded) from the data.
  4. Writes README.md, README.zh-CN.md and data/catalog.json, and keeps the same numbers in SKILL.md and the
     plugin manifests in step.

data/catalog.json doubles as the "first seen" ledger: the first sync that sees a slug stamps it with that
catalog's date, and the date never changes afterwards. That is what the "Latest Additions" block is sorted by.
On the very first run (no ledger yet) the older public reports index is used to tell long-standing entries
from the newest batch.

Running it twice against the same catalog changes nothing: no clock, no randomness, stable sort orders.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = 'komako-workshop/awesome-tested-design-skills'
SITE = 'https://stringers.io'
GALLERY = {'en': SITE + '/en/skills/', 'zh': SITE + '/skills/'}   # public links written into the READMEs
PAGE_PATH = {'en': '/en/skills/', 'zh': '/skills/'}                # fetched relative to --base-url
REPORTS_INDEX_PATH = '/skills/reports/index.json'                  # only read once, to seed the ledger
README = {'en': 'README.md', 'zh': 'README.zh-CN.md'}
LEDGER = os.path.join('data', 'catalog.json')
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9._-]*$')
REPO_RE = re.compile(r'^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')
HAN_RE = re.compile(r'[⺀-⿟々-〇〡-〩〸-〻぀-ヿ㐀-䶿一-鿿豈-﫿]')

FEATURED_BADGE = '值得装'          # catalog value for "worth installing"
LATEST_ROWS = 12                   # rows shown under Latest Additions
LATEST_MIN_ROWS = 8                # older batches are pulled in until at least this many rows are shown

# (key, English title, Chinese title, English blurb, Chinese blurb)
CATEGORIES = (
    ('ui-web', 'UI & Web', '界面与网页',
     'Landing pages, dashboards, mobile app screens, component kits, design systems.',
     '落地页、后台与仪表盘、手机 App 界面、组件库、设计系统。'),
    ('scroll-motion', 'Scroll & Motion', '滚动与动效',
     'Scroll storytelling, micro-interactions, animation libraries, transitions.',
     '滚动叙事、微交互、动画库、转场。'),
    ('3d-webgl', '3D & WebGL', '3D 与 WebGL',
     'three.js scenes, shaders, Blender pipelines, interactive 3D.',
     'three.js 场景、着色器、Blender 流程、可交互 3D。'),
    ('video-remotion', 'Video & Remotion', '视频与 Remotion',
     'Launch films, explainers, code-rendered video, voiceover and editing workflows.',
     '发布片、讲解视频、代码渲染视频、配音与剪辑工作流。'),
    ('slides-decks', 'Slides & Decks', '幻灯片与演示',
     'Pitch decks, editable PPTX, HTML slides, carousels.',
     '路演稿、可编辑 PPTX、网页幻灯片、轮播图文。'),
    ('diagrams-infographics', 'Diagrams & Infographics', '图表与信息图',
     'Architecture diagrams, charts, paper figures, infographics.',
     '架构图、数据图表、论文配图、信息图。'),
    ('brand-posters', 'Brand & Posters', '品牌与海报',
     'Logos, brand kits, posters, covers, illustrations, icons, social cards.',
     '标志、品牌手册、海报、封面、插画、图标、社交卡片。'),
    ('other', 'Other', '其他',
     'Tested design Skills that fit none of the groups above.',
     '不属于以上分组的实测设计 Skill。'),
)
CATEGORY_KEYS = tuple(c[0] for c in CATEGORIES)

# The catalog's own four top-level groups, refined with its `medium` tags and, for print work, a keyword pass
# over the English name / title / intro. Keyword rules are ordered: the first hit wins.
SLIDES_WORDS = re.compile(r'slide|deck|\bppt|pptx|presentation|keynote|pitch')
DIAGRAM_WORDS = re.compile(r'diagram|chart|infographic|mermaid|excalidraw|draw\.?io|flowchart|mind ?map|whiteboard'
                           r'|\bfigures?\b|\bgraph|data.?viz|tikz|blueprint|visuali[sz]|\bplot')
BRAND_WORDS = re.compile(r'logo|brand|poster|cover|icon|illustrat|\bcards?\b|carousel|zine|\bfont|sticker|pixel|image'
                         r'|xiaohongshu|wechat|e-?commerce|photo|\bip\b|stamp|mascot|typeface|drawing|paint|sprite'
                         r'|art director|banner|thumbnail|social')

LICENSE_LABEL = {'': ('—', '—'), 'Unknown': ('—', '—'), 'NOASSERTION': ('Custom', '自定义')}

# Sentence ends for the one-line takeaway. English: a period that really ends a sentence (not "vs." / "e.g.").
EN_SENTENCE_END = re.compile(r'(?<!\bvs)(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bFig)(?<!\bNo)[.!?](?=["”’)]?\s+["“(]?[A-Z0-9])')
ZH_SENTENCE_END = re.compile(r'[。！？；;]')
TAKEAWAY = {  # (shortest acceptable, longest allowed) in characters
    ('en', 'featured'): (60, 190), ('en', 'catalog'): (50, 130),
    ('zh', 'featured'): (22, 74), ('zh', 'catalog'): (18, 56),
}

# Numbers that also live outside the READMEs. `{name}` stands for one integer; each line must match exactly once.
COUNT_LINES = {
    os.path.join('skills', 'find-design-skills', 'SKILL.md'): (
        'Backed by {tested} Skills tested with vs. without on the same brief ({usable} cards, {excluded} excluded)',
        '**{tested} open-source design Skills, each run on the same brief with and without the Skill**: '
        '{usable} recommendable test cards plus a {excluded}-entry excluded list',
        '# expect {usable}',
        '`cards/<slug>.md` ({usable} cards)',
        '(the {excluded} excluded Skills)',
        'never one of the {excluded} in `excluded.md`',
    ),
    os.path.join('.claude-plugin', 'plugin.json'): (
        'shortlist {tested} tested open-source design Skills',
    ),
    os.path.join('.claude-plugin', 'marketplace.json'): (
        'shortlists {tested} tested open-source design Skills',
        'shortlist {tested} tested open-source design Skills',
    ),
}


class SyncError(RuntimeError):
    """The live data is missing, malformed, or would shrink the list in a way that looks like an outage."""


# ── fetch & parse ──────────────────────────────────────────────────────────────────────────────────────────

def fetch(url, binary=False):
    request = urllib.request.Request(url, headers={'User-Agent': 'curl/8', 'Accept': '*/*'})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
    except Exception as error:  # network errors, HTTP errors, bad TLS: all mean "do not touch the READMEs"
        raise SyncError('could not fetch %s: %s' % (url, error))
    return body if binary else body.decode('utf-8')


def find_asset(html, page_url, stem):
    """URL of the `<stem>.<hash>.js` asset the page references (script src or catalog link href)."""
    found = re.findall(r'<script[^>]+src="((?:[^"]*/)?%s\.[0-9a-f]{6,}\.js)"' % re.escape(stem), html)
    if not found:
        found = re.findall(r'<link[^>]+href="((?:[^"]*/)?%s\.[0-9a-f]{6,}\.js)"' % re.escape(stem), html)
    if not found:
        raise SyncError('%s no longer loads %s.<hash>.js' % (page_url, stem))
    return urllib.parse.urljoin(page_url, found[0])


def read_globals(script, url):
    """The catalog file is a list of `const NAME=<json>` statements; return {NAME: value}."""
    out, decoder = {}, json.JSONDecoder()
    for match in re.finditer(r'(?m)^(?:const|let|var)\s+([A-Z_]+)\s*=\s*', script):
        try:
            out[match.group(1)] = decoder.raw_decode(script, match.end())[0]
        except ValueError:
            continue
    for name in ('SKILLS_BOOT', 'PAIRS'):
        if not isinstance(out.get(name), dict):
            raise SyncError('%s has no usable %s' % (url, name))
    return out


def load_catalog(base_url, lang):
    page_url = base_url + PAGE_PATH[lang]
    html = fetch(page_url)
    catalog_url = find_asset(html, page_url, 'catalog-' + lang)
    app_url = find_asset(html, page_url, 'app')
    data = read_globals(fetch(catalog_url), catalog_url)
    boot = data['SKILLS_BOOT']
    skills, mined = boot.get('skills'), boot.get('mined')
    if not isinstance(skills, list) or not isinstance(mined, list):
        raise SyncError('%s: SKILLS_BOOT.skills / SKILLS_BOOT.mined are not lists' % catalog_url)
    for item in skills + mined:
        if not isinstance(item, dict) or not SLUG_RE.match(str(item.get('slug', ''))):
            raise SyncError('%s: entry with an unusable slug: %r' % (catalog_url, str(item)[:80]))
    return {
        'skills': skills, 'mined': mined, 'pairs': data['PAIRS'],
        'updated_at': str(boot.get('updated_at') or ''), 'declared_total': boot.get('total_tested'),
        'catalog_file': catalog_url.rsplit('/', 1)[-1], 'app_url': app_url,
    }


def check_deep_links(app_script, app_url):
    """Fail loudly if the gallery stops reading #compare=<slug> / #s=<slug>: better no sync than dead links."""
    for key in ('compare', 's'):
        if not re.search(r"""\.get\(\s*['"]%s['"]\s*\)""" % key, app_script):
            raise SyncError('%s no longer reads the #%s=<slug> deep link' % (app_url, key))


def load_live(base_url):
    cat = {lang: load_catalog(base_url, lang) for lang in ('en', 'zh')}
    check_deep_links(fetch(cat['en']['app_url']), cat['en']['app_url'])
    for group in ('skills', 'mined'):
        en, zh = ([item['slug'] for item in cat[lang][group]] for lang in ('en', 'zh'))
        if sorted(en) != sorted(zh) or len(set(en)) != len(en):
            raise SyncError('the English and Chinese catalogs list different %s (deploy in progress?)' % group)
    if set(i['slug'] for i in cat['en']['skills']) & set(i['slug'] for i in cat['en']['mined']):
        raise SyncError('a slug is both usable and excluded')
    return cat


# ── model ──────────────────────────────────────────────────────────────────────────────────────────────────

def categorize(item):
    """Category key for one English catalog entry."""
    group, medium = item.get('cat'), set(item.get('medium') or ())
    if group == 'UI':
        return 'ui-web'
    if group == '动效':
        return '3d-webgl' if '3d' in medium else 'scroll-motion'
    if group == '视频':
        return 'video-remotion'
    if group == '平面':
        text = ' '.join(str(item.get(f) or '') for f in ('slug', 'name', 'native_name', 'title', 'intro')).lower()
        if 'slides' in medium and SLIDES_WORDS.search(text):
            return 'slides-decks'
        if DIAGRAM_WORDS.search(text):
            return 'diagrams-infographics'
        if BRAND_WORDS.search(text):
            return 'brand-posters'
        if 'slides' in medium:
            return 'slides-decks'
    return 'other'


def halfwidth(text):
    """English output only: full-width punctuation that slipped into a name becomes its ASCII twin."""
    text = text.replace('（', ' (').replace('）', ') ').replace('，', ', ').replace('：', ': ').replace('；', '; ')
    return ' '.join(text.split()).replace('( ', '(').replace(' )', ')')


def clean(text, lang):
    text = ' '.join(str(text or '').split())
    return halfwidth(text) if lang == 'en' else text


def takeaway(text, lang, kind):
    """First sentence(s) of a test verdict, cut to one table-friendly line."""
    shortest, longest = TAKEAWAY[(lang, kind)]
    end = EN_SENTENCE_END if lang == 'en' else ZH_SENTENCE_END
    cut = 0
    for stop in [match.end() for match in end.finditer(text)] + [len(text)]:
        if cut and stop > longest:
            break
        cut = stop
        if cut >= shortest:
            break
    line = text[:cut]
    if lang == 'zh':
        line = line.rstrip('；;')
        if len(line) > longest:
            line = line[:longest - 1].rstrip('，、：:（( ') + '…'
        return line
    if len(line) > longest:
        line = line[:longest - 1]
        line = line[:line.rfind(' ')] if ' ' in line else line
        line = line.rstrip(' ,;:—–-(') + '…'
    return line


def english_or_fallback(item, field, fallbacks, warnings):
    """English text must stay English: if a field still carries Chinese, fall back instead of publishing it."""
    for name in (field,) + tuple(fallbacks):
        value = clean(item.get(name), 'en')
        if value and not HAN_RE.search(value):
            if name != field:
                warnings.append('%s: English `%s` is not translated, used `%s`' % (item['slug'], field, name))
            return value
    warnings.append('%s: no English text for `%s`' % (item['slug'], field))
    return ''


def build_entries(cat, warnings):
    """One merged record per slug, in catalog order (usable first, then excluded)."""
    entries = []
    zh_by_slug = {item['slug']: item for item in cat['zh']['skills'] + cat['zh']['mined']}
    for status_group in ('skills', 'mined'):
        for en in cat['en'][status_group]:
            zh, slug = zh_by_slug[en['slug']], en['slug']
            excluded = status_group == 'mined'
            repo = str(en.get('repo') or '')
            entry = {
                'slug': slug,
                'status': 'excluded' if excluded else 'worth' if en.get('badge') == FEATURED_BADGE else 'usable',
                'category': categorize(en),
                'repo': repo if REPO_RE.match(repo) else '',
                'stars': max(0, int(en.get('stars') or 0)),
                'license': str(en.get('license') or ''),
                'paired': slug in cat['en']['pairs'],
                'name': {
                    'en': english_or_fallback(en, 'name', ('native_name', 'slug'), warnings),
                    'zh': clean(zh.get('name'), 'zh') or slug,
                },
            }
            if excluded:
                entry['reason'] = {
                    'en': english_or_fallback(en, 'mine_reason', ('verdict',), warnings),
                    'zh': clean(zh.get('mine_reason') or zh.get('verdict'), 'zh'),
                }
            else:
                verdict = {'en': english_or_fallback(en, 'verdict', ('intro', 'title'), warnings),
                           'zh': clean(zh.get('verdict') or zh.get('intro'), 'zh')}
                entry['takeaway'] = {(lang, kind): takeaway(verdict[lang], lang, kind)
                                     for lang in ('en', 'zh') for kind in ('featured', 'catalog')}
            entries.append(entry)
    return entries


def catalog_date(cat):
    stamp = max(cat['en']['updated_at'], cat['zh']['updated_at'])
    if not re.match(r'^\d{4}-\d{2}-\d{2}', stamp):
        raise SyncError('the catalog carries no usable updated_at (%r)' % stamp)
    return stamp


def compute_stats(cat, entries):
    by_status = {'worth': 0, 'usable': 0, 'excluded': 0}
    for entry in entries:
        by_status[entry['status']] += 1
    usable = by_status['worth'] + by_status['usable']
    return {
        'tested': usable + by_status['excluded'],
        'usable': usable,
        'worth_installing': by_status['worth'],
        'comparisons': len(cat['en']['pairs']),
        'excluded': by_status['excluded'],
    }


# ── ledger (data/catalog.json) ─────────────────────────────────────────────────────────────────────────────

def read_ledger(root):
    path = os.path.join(root, LEDGER)
    if not os.path.isfile(path):
        return None
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def seed_first_seen(base_url, slugs, today):
    """First run only: entries already in the older public reports index get that index's date."""
    try:
        index = json.loads(fetch(base_url + REPORTS_INDEX_PATH))
        older = {str(item.get('slug')) for item in index['skills']}
        stamp = str(index.get('updated_at') or '')[:10]
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', stamp) or stamp > today or not older & set(slugs):
            raise ValueError('index is not an older snapshot of this catalog')
    except (SyncError, ValueError, KeyError, TypeError) as error:
        print('note: ledger seeded with one date for every entry (%s)' % error, file=sys.stderr)
        return {slug: today for slug in slugs}
    return {slug: (stamp if slug in older else today) for slug in slugs}


def update_ledger(previous, entries, today, base_url):
    """Return {slug: record}. `first_seen` is written once and kept for good, even if a slug leaves and returns."""
    live = [entry['slug'] for entry in entries]
    if previous is None:
        first_seen, old = seed_first_seen(base_url, live, today), {}
    else:
        old = previous.get('skills') or {}
        first_seen = {slug: record.get('first_seen') for slug, record in old.items()}
    records = {}
    for entry in entries:
        records[entry['slug']] = {'status': entry['status'], 'category': entry['category'],
                                  'first_seen': first_seen.get(entry['slug']) or today}
    for slug, record in old.items():
        if slug not in records:   # no longer in the catalog: keep the date, drop it from the READMEs
            records[slug] = {'status': 'gone', 'category': record.get('category') or 'other',
                             'first_seen': record.get('first_seen') or today}
    return records


def render_ledger(cat, stats, records, today):
    head = {
        'schema': 1,
        'about': 'Generated by scripts/generate_readme.py from the live catalog. Do not edit by hand.',
        'source': {
            'gallery_en': GALLERY['en'], 'gallery_zh': GALLERY['zh'],
            'catalog_en': cat['en']['catalog_file'], 'catalog_zh': cat['zh']['catalog_file'],
            'app': cat['en']['app_url'].rsplit('/', 1)[-1], 'updated_at': today,
        },
        'stats': stats,
    }
    lines = [json.dumps(head, ensure_ascii=False, indent=2)[:-2] + ',', '  "skills": {']
    rows = ['    %s: %s' % (json.dumps(slug), json.dumps(records[slug], ensure_ascii=False, sort_keys=True))
            for slug in sorted(records)]
    lines.append(',\n'.join(rows))
    lines.append('  }\n}')
    return '\n'.join(lines) + '\n'


# ── markdown helpers ───────────────────────────────────────────────────────────────────────────────────────

def cell(text):
    """Escape free text for a GitHub table cell: no column breaks, no accidental markup, no math mode."""
    text = text.replace('\\', '\\\\')
    for char in '|*_`[]~':
        text = text.replace(char, '\\' + char)
    return text.replace('<', '&lt;').replace('>', '&gt;').replace('$', '&#36;')


def stars(count):
    return '%.1fk' % (count / 1000.0) if count >= 1000 else str(count)


def license_label(entry, lang):
    en, zh = LICENSE_LABEL.get(entry['license'], (entry['license'],) * 2)
    return cell(en if lang == 'en' else zh)


def preview_url(entry, lang):
    return '%s#%s=%s' % (GALLERY[lang], 'compare' if entry['paired'] else 's', entry['slug'])


def name_cell(entry, lang):
    label = cell(entry['name'][lang])
    return '[%s](https://github.com/%s)' % (label, entry['repo']) if entry['repo'] else label


def preview_cell(entry, lang):
    """`&nbsp;` keeps the label on one line in GitHub's narrow last column."""
    return '[▶&nbsp;%s](%s)' % ('Preview' if lang == 'en' else '预览', preview_url(entry, lang))


def nowrap_date(date):
    return date.replace('-', '&#8209;')   # non-breaking hyphens: the date column never wraps


def plural(count, noun):
    return '%d %s' % (count, noun if count == 1 else noun + 's')


def by_stars(entries):
    return sorted(entries, key=lambda e: (-e['stars'], e['slug']))


def skill_table(entries, lang, kind):
    head = ('| Name | Stars | License | Tested takeaway | Preview |' if lang == 'en'
            else '| 名称 | Star | 协议 | 一句话实测结论 | 预览 |')
    rows = [head, '| --- | ---: | --- | --- | --- |']
    for e in by_stars(entries):
        rows.append('| %s | %s | %s | %s | %s |' % (
            name_cell(e, lang), stars(e['stars']), license_label(e, lang),
            cell(e['takeaway'][(lang, kind)]), preview_cell(e, lang)))
    return '\n'.join(rows)


def badge(label, message, color, style=''):
    def part(text):
        return urllib.parse.quote(text.replace('-', '--').replace('_', '__'), safe='')
    return 'https://img.shields.io/badge/%s-%s-%s%s' % (part(label), part(message), color,
                                                        '?style=' + style if style else '.svg')


def latest_batches(entries, records):
    """Newest usable entries: whole batches, newest first, until there are enough rows to show."""
    usable = [e for e in entries if e['status'] != 'excluded']
    dates = sorted({records[e['slug']]['first_seen'] for e in entries}, reverse=True)
    rows, shown_dates = [], []
    for date in dates:
        batch = [e for e in usable if records[e['slug']]['first_seen'] == date]
        if not batch:
            continue
        batch.sort(key=lambda e: (e['status'] != 'worth', -e['stars'], e['slug']))
        rows.extend((date, e) for e in batch)
        shown_dates.append(date)
        if len(rows) >= LATEST_MIN_ROWS:
            break
    newest = dates[0] if dates else ''
    return {
        'rows': rows[:LATEST_ROWS],
        'newest': newest,
        'single_date': len(dates) <= 1,   # nothing to compare against yet
        'newest_usable': sum(1 for e in usable if records[e['slug']]['first_seen'] == newest),
        'newest_excluded': sum(1 for e in entries
                               if e['status'] == 'excluded' and records[e['slug']]['first_seen'] == newest),
    }


# ── the two READMEs ────────────────────────────────────────────────────────────────────────────────────────

def render_readme(lang, entries, records, stats, today):
    en = lang == 'en'
    T = (lambda english, chinese: english) if en else (lambda english, chinese: chinese)
    gallery = GALLERY[lang]
    n = dict(stats, rest=stats['usable'] - stats['worth_installing'])
    worth = [e for e in entries if e['status'] == 'worth']
    rest = [e for e in entries if e['status'] == 'usable']
    excluded = by_stars([e for e in entries if e['status'] == 'excluded'])
    title = {c[0]: (c[1] if en else c[2]) for c in CATEGORIES}
    blurb = {c[0]: (c[3] if en else c[4]) for c in CATEGORIES}
    out = []
    add = out.append

    # Hero
    add('<!-- Generated by scripts/generate_readme.py from the live catalog at %s — do not edit by hand. -->' % gallery)
    add('<div align="center">\n')
    add('# Awesome Tested Design Skills\n')
    add(T('**Stop installing blind from X hype threads.**\n',
          '**每日自动更新的开源设计 Skill 实测榜单 —— 别再跟着 X 上的热帖盲装了。**\n'))
    add(T('Every open-source design Skill below was run on the same brief **with vs. without the Skill** —<br>\n'
          'preview real outputs & side-by-side videos before installing. Updated automatically every day.\n',
          '下面每一个开源设计 Skill，都用同一份需求跑过「装」和「不装」两遍 ——<br>\n'
          '先看真实成品和左右对比视频，再决定装不装。每天自动更新。\n'))
    add('[![Awesome](https://awesome.re/badge.svg)](https://awesome.re)')
    add('[![%s](%s)](%s)' % (
        T('%d+ tested · updated daily' % n['tested'], '%d+ 项实测 · 每日更新' % n['tested']),
        badge('%d+ tested' % n['tested'], 'updated daily', '141413'), gallery))
    add('[![%s](%s)](%s)' % (
        T('%d with vs. without comparisons' % n['comparisons'], '%d 组装与不装对比' % n['comparisons']),
        badge(str(n['comparisons']), 'with vs. without comparisons', '2e9f6b'), gallery))
    add('[![%s](%s)](#publicly-excluded)' % (
        T('%d publicly excluded' % n['excluded'], '%d 项公开排雷' % n['excluded']),
        badge(str(n['excluded']), 'publicly excluded', 'c0392b')))
    add('[![CI](https://github.com/%s/actions/workflows/ci.yml/badge.svg)](https://github.com/%s/actions/workflows/ci.yml)'
        % (REPO, REPO))
    add('[![License: MIT](%s)](LICENSE)\n' % badge('license', 'MIT', '2e9f6b'))
    add(T('**English** · [Chinese](README.zh-CN.md)\n', '[English](README.md) · **中文**\n'))
    add('[![%s](%s)](%s)\n' % (
        T('Browse the interactive video gallery', '打开可交互的视频对比库'),
        badge('▶ Browse Interactive Video Gallery →', 'stringers.io', '141413', 'for-the-badge'), gallery))
    add('</div>\n')
    add('[![%s](assets/before-after-showcase.png)](%s)\n' % (
        T('Three real with/without comparisons from the test library: scroll motion, UI, and 3D',
          '实测库里的三组真实对比：滚动动效、界面、3D'), gallery))
    add(T('<p align="center"><sub>Real captures from the test library. Same brief, same model — the only difference is the Skill.</sub></p>\n',
          '<p align="center"><sub>实测库里的真实截图。同一份需求、同一个模型，唯一的变量是装没装这个 Skill。</sub></p>\n'))
    add(T('**%(tested)d open-source design Skills tested side-by-side** (with vs. without on the same brief) · '
          '**%(usable)d curated cards** · **%(worth_installing)d worth installing** · '
          '**%(comparisons)d with/without comparisons** · **%(excluded)d publicly excluded**\n' % n,
          '**%(tested)d 个开源设计 Skill 同题实测**（装与不装各跑一遍）· **%(usable)d 张可用卡片** · '
          '**%(worth_installing)d 项值得装** · **%(comparisons)d 组装与不装对比** · **%(excluded)d 项公开排雷**\n' % n))
    add(T('Catalog last updated **%s**. Every `▶ Preview` link opens that Skill\'s side-by-side comparison on '
          '[stringers.io/en/skills](%s) — free, no login.\n' % (today, gallery),
          '榜单数据更新于 **%s**。每一行的「▶ 预览」都直接打开该 Skill 在 [stringers.io/skills](%s) 上的左右对比，'
          '免费、不用登录。\n' % (today, gallery)))

    # Built-in agent Skill
    add(T('### Prefer to ask your agent?\n', '### 想直接问你的 Agent？\n'))
    add(T('This repo also ships `find-design-skills`, a tiny Agent Skill for Claude Code, Cursor, Codex & Meta Muse that searches '
          'this same tested library and answers with a verified shortlist plus a comparison link:\n',
          '本仓库同时内置了一个很小的 Agent Skill `find-design-skills`（支持 Claude Code、Cursor、Codex、Meta Muse）：'
          '它检索的就是这份实测库，回你一份核对过的候选清单和一条对比链接：\n'))
    add('```bash\nnpx skills add %s\n```\n' % REPO)
    add(T('Using **Meta Muse**? Paste this directly into Muse chat (Muse clones the repo and installs `find-design-skills` into its own custom skills after your two safety approvals — no `npx` needed):\n',
          '用 **Meta Muse**？直接在 Muse 聊天里发下面这句（按提示点两次确认后，Muse 会把 `find-design-skills` 装进自己的自定义 Skill，不用跑 `npx`）：\n'))
    add(T('```text\nInstall find-design-skills from https://github.com/%s into your custom skills.\n```\n' % REPO,
          '```text\n帮我安装 https://github.com/%s 里的 find-design-skills 到你的自定义 Skill。\n```\n' % REPO))
    add(T('```text\n'
          "# 1. Describe what you're building\n"
          "I'm building a SaaS landing page with Apple-style scroll animations. Shortlist the best open-source design skills.\n"
          '# 2. Point it at your current repo\n'
          "Look at my current project's stack and pick a few design skills for de-AI-ing the admin UI.\n"
          '```\n',
          '```text\n'
          '# 1. 说清你要做什么\n'
          '我要做一个带苹果风滚动动效的 SaaS 落地页，帮我挑几个最合适的开源设计 Skill。\n'
          '# 2. 让它看你当前的仓库\n'
          '看看我当前项目的技术栈，挑几个能给后台界面去 AI 味的设计 Skill。\n'
          '```\n'))
    add('[![%s](assets/hero-advisor-board.png)](%s)\n' % (
        T('A real advisor board generated by the built-in Skill: seven tested picks for a SaaS landing page with Apple-style scroll motion',
          '内置 Skill 生成的一份真实选型看板：为「苹果风滚动动效的 SaaS 落地页」挑出的七个实测候选'), gallery))
    add(T('<p align="center"><sub>A real board the built-in Skill generated — ranked picks, why each one fits <b>your</b> brief, '
          'and the pitfall found in testing. Advisor only: it never installs a Skill and never edits your code. '
          '<a href="#built-in-agent-skill">More ↓</a></sub></p>\n',
          '<p align="center"><sub>内置 Skill 生成的真实看板：排好序的候选、每一个为什么适合<b>你的</b>需求、实测踩到的坑。'
          '它只做选型顾问，绝不替你安装，也不改你的代码。<a href="#built-in-agent-skill">详见 ↓</a></sub></p>\n'))

    # Contents
    add('<a id="contents"></a>\n')
    add(T('## Contents\n', '## 目录\n'))
    present = [key for key in CATEGORY_KEYS if any(e['category'] == key for e in worth)]
    add(T('- [🔥 Latest Additions](#latest-additions)', '- [🔥 最近新测上榜](#latest-additions)'))
    add(T('- [⭐ Worth Installing](#worth-installing) — %d tested picks, by category' % n['worth_installing'],
          '- [⭐ 实测值得装](#worth-installing) —— %d 项，按品类分组' % n['worth_installing']))
    for key in present:
        add('  - [%s](#worth-%s) (%d)' % (title[key], key, sum(1 for e in worth if e['category'] == key)))
    add(T('- [📦 Full Catalog](#full-catalog) — the other %d usable Skills' % n['rest'],
          '- [📦 完整目录](#full-catalog) —— 其余 %d 项备选可用' % n['rest']))
    add(T('- [🚫 Publicly Excluded](#publicly-excluded) — %d tested duds' % n['excluded'],
          '- [🚫 公开排雷](#publicly-excluded) —— %d 项实测不推荐' % n['excluded']))
    add(T('- [🤖 Built-in Agent Skill](#built-in-agent-skill)', '- [🤖 内置 Agent Skill](#built-in-agent-skill)'))
    add(T('- [🔬 Methodology & Daily Auto-Updates](#methodology)\n', '- [🔬 实测方法与每日自动更新](#methodology)\n'))

    # Latest additions
    latest = latest_batches(entries, records)
    add('<a id="latest-additions"></a>\n')
    add(T('## 🔥 Latest Additions\n', '## 🔥 最近新测上榜\n'))
    if latest['single_date']:
        add(T('This list was first synced on %s, so every entry shares one date. Until the next batch lands, '
              'here are the most-starred picks.\n' % latest['newest'],
              '本榜单首次同步于 %s，所有条目的入库日期相同。下一批入库前，先展示 Star 最高的几项。\n' % latest['newest']))
    else:
        extra = latest['newest_usable'] - sum(1 for date, _e in latest['rows'] if date == latest['newest'])
        line = T('**%s passed testing and joined the list with the %s update.**' % (plural(latest['newest_usable'], 'Skill'), latest['newest']),
                 '**%s 这一批新增了 %d 个通过实测的 Skill**。' % (latest['newest'], latest['newest_usable']))
        line += T(' The highlights are below', '下面是其中的亮点')
        if extra > 0:
            line += T('; the other %d are in the lists further down' % extra, '，其余 %d 项见下方各榜单' % extra)
        line += T('.', '。')
        if latest['newest_excluded']:
            line += T(' The same batch also sent %s to the [excluded list](#publicly-excluded).' % plural(latest['newest_excluded'], 'project'),
                      '同一批里还有 %d 个项目进了[排雷名单](#publicly-excluded)。' % latest['newest_excluded'])
        add(line + '\n')
    add(T('| Name | Category | Stars | Tested takeaway | Preview | Added |',
          '| 名称 | 品类 | Star | 一句话实测结论 | 预览 | 入库 |'))
    add('| --- | --- | ---: | --- | --- | --- |')
    for date, e in latest['rows']:
        add('| %s%s | %s | %s | %s | %s | %s |' % (
            '⭐ ' if e['status'] == 'worth' else '', name_cell(e, lang), title[e['category']], stars(e['stars']),
            cell(e['takeaway'][(lang, 'featured')]), preview_cell(e, lang), nowrap_date(date)))
    add('')
    add(T('<sub>⭐ = made the Worth Installing list. The rest are situational: usable, but only for the right brief.</sub>\n',
          '<sub>⭐ = 进入「值得装」榜单；其余为看场景备选：能用，但要对上合适的需求。</sub>\n'))

    # Worth installing
    add('<a id="worth-installing"></a>\n')
    add(T('## ⭐ Worth Installing\n', '## ⭐ 实测值得装\n'))
    add(T('The **%d** Skills that held up best when run with vs. without on the same brief, grouped by what you are making '
          'and sorted by GitHub stars. A star count is not the verdict — read the takeaway, then hit `▶ Preview`.\n' % n['worth_installing'],
          '同一份需求装与不装各跑一遍后，表现最站得住的 **%d** 个 Skill。按你要做的东西分组，组内按 GitHub Star 排序。'
          'Star 数不等于结论 —— 先看一句话结论，再点「▶ 预览」。\n' % n['worth_installing']))
    add(' · '.join('[%s](#worth-%s)' % (title[key], key) for key in present) + '\n')
    for key in present:
        group = [e for e in worth if e['category'] == key]
        add('<a id="worth-%s"></a>\n' % key)
        add('### %s (%d)\n' % (title[key], len(group)))
        add(blurb[key] + '\n')
        add(skill_table(group, lang, 'featured') + '\n')
        add(T('<sub>[↑ Back to contents](#contents)</sub>\n', '<sub>[↑ 回到目录](#contents)</sub>\n'))

    # Full catalog
    add('<a id="full-catalog"></a>\n')
    add(T('## 📦 Full Catalog\n', '## 📦 完整目录\n'))
    add(T('The other **%(rest)d** usable Skills. Each one works, but only for the right brief or with a caveat — the takeaway says '
          'which. Together with the %(worth_installing)d above, that is all **%(usable)d** tested cards. Click a category to expand it.\n' % n,
          '其余 **%(rest)d** 项备选可用：都能用，但要对上场景或带着附加条件，一句话结论里写明了。'
          '加上上面的 %(worth_installing)d 项，就是全部 **%(usable)d** 张实测卡片。点开品类即可展开。\n' % n))
    for key in CATEGORY_KEYS:
        group = [e for e in rest if e['category'] == key]
        if not group:
            continue
        add('<details>')
        add('<summary><b>%s</b> · %s</summary>\n' % (
            title[key].replace('&', '&amp;'), T('%d more' % len(group), '另有 %d 项' % len(group))))
        add(skill_table(group, lang, 'catalog') + '\n')
        add('</details>\n')

    # Excluded
    add('<a id="publicly-excluded"></a>\n')
    add(T('## 🚫 Publicly Excluded\n', '## 🚫 公开排雷\n'))
    if excluded:
        top = excluded[0]
        popular = sum(1 for e in excluded if e['stars'] >= 400)
        add(T('**%d tested duds, listed in the open.** Each of these was run on the same brief and then dropped: archived, not actually '
              'installable, a broken installer, a login or billing wall, failed output — or simply no better than the bare model. '
              'Popular does not mean useful: %d of them %s 400★ or more, and the most-starred one, %s, has %s★. '
              'The built-in Skill will never recommend any of these.\n'
              % (n['excluded'], popular, 'has' if popular == 1 else 'have', cell(top['name']['en']), stars(top['stars'])),
              '**%d 个实测踩雷项，全部公开。** 它们都用同一份需求跑过，然后被排除：仓库已归档、其实不是可安装的 Skill、安装失效、'
              '要登录或计费、直出翻车，或者装了和裸跑没有差别。热门不等于好用：其中 %d 个有 400★ 以上，Star 最高的 %s 有 %s★。'
              '内置 Skill 永远不会推荐它们。\n'
              % (n['excluded'], popular, cell(top['name']['zh']), stars(top['stars']))))
        add(T('| Name | Stars | Why it was excluded | Preview |', '| 名称 | Star | 排除原因 | 预览 |'))
        add('| --- | ---: | --- | --- |')
        for e in excluded:
            add('| %s | %s | %s | %s |' % (name_cell(e, lang), stars(e['stars']), cell(e['reason'][lang]), preview_cell(e, lang)))
        add('')
    add(T('<sub>[↑ Back to contents](#contents)</sub>\n', '<sub>[↑ 回到目录](#contents)</sub>\n'))

    # Built-in agent Skill
    add('<a id="built-in-agent-skill"></a>\n')
    add(T('## 🤖 Built-in Agent Skill\n', '## 🤖 内置 Agent Skill\n'))
    add(T('`find-design-skills` turns this list into something your coding agent can query. Ask in plain words, or point it at your '
          'repo (read-only), and it replies in your language with a ranked shortlist, one tested caveat per pick, and a '
          'comparison link. The whole Skill is a single [`SKILL.md`](skills/find-design-skills/SKILL.md).\n',
          '`find-design-skills` 把这份榜单变成你的编码 Agent 能直接检索的能力。用大白话提需求，或者让它只读地看一眼你的仓库，'
          '它会用你的语言回一份排好序的候选清单、每项一条实测避坑提示，外加一条对比链接。'
          '整个 Skill 只有一个 [`SKILL.md`](skills/find-design-skills/SKILL.md)。\n'))
    add(T('| Where | Command |', '| 场景 | 命令 |'))
    add('| --- | --- |')
    add('| %s | `npx skills add %s` |' % (T('Any agent (interactive)', '任意 Agent（交互式）'), REPO))
    add('| %s | `npx skills add %s -g -y` |' % (T('Global, no prompts', '全局安装、免确认'), REPO))
    add('| %s | `/plugin marketplace add %s` %s `/plugin install find-design-skills@find-design-skills` |'
        % (T('Claude Code plugin', 'Claude Code 插件'), REPO, T('then', '然后')))
    add('| %s | %s |' % (
        'Meta Muse',
        T('Send in chat: `Install find-design-skills from https://github.com/%s into your custom skills` (approve GitHub access + install prompt)' % REPO,
          '聊天直发：`帮我安装 https://github.com/%s 里的 find-design-skills 到你的自定义 Skill`（点两次安全确认即可）' % REPO)))
    add('| %s | %s |\n' % (
        T('By hand', '手动'),
        T("copy [`skills/find-design-skills/`](skills/find-design-skills/) into your agent's skills folder",
          '把 [`skills/find-design-skills/`](skills/find-design-skills/) 复制到 Agent 的 skills 目录')))
    add(T('- **Evidence, not vibes.** Every pick comes from a test card. If a name has no card, the Skill will not recommend it.\n'
          '- **Fits your stack.** Vue-only Skills are never pitched to a React project; paid-service Skills are dropped when you ask for free and local.\n'
          '- **Advisor only.** It reads and recommends. It never installs a Skill and never touches your code.\n'
          '- **Nothing to set up.** No account, no sign-in, no configuration. One public download of a small card pack, cached for 24 hours.\n'
          '- **A rule of thumb from testing.** Reach first for Skills built around one job (a toolchain or a workflow) and for Skills '
          'that teach a method. Do not install several look-alike style templates at once — pick one, preview it, then decide.\n',
          '- **看证据，不看感觉。** 每一个推荐都来自一张实测卡片；没有卡片的名字，Skill 不会推荐。\n'
          '- **对得上你的技术栈。** 不会给 React 项目推只支持 Vue 的 Skill；你说要免费、本地跑，依赖付费服务的就直接剔除。\n'
          '- **只做顾问。** 它只读、只推荐，绝不替你安装 Skill，也不碰你的代码。\n'
          '- **零配置。** 不用账号、不用登录、不用配置，只公开下载一次很小的卡片包，缓存 24 小时。\n'
          '- **一条实测经验。** 优先考虑专做一件事的垂直工具链 / 工作流型 Skill，以及讲方法论的 Skill；'
          '不要一次盲装好几个同类样式模板 —— 先挑一个，看过预览再决定。\n'))
    add(T('Needs `bash`, `curl`, `tar`, and `python3` — already on macOS and Linux; on Windows use WSL or Git Bash.\n',
          '依赖 `bash`、`curl`、`tar`、`python3`，macOS 和 Linux 自带；Windows 请用 WSL 或 Git Bash。\n'))

    # Methodology
    add('<a id="methodology"></a>\n')
    add(T('## 🔬 Methodology & Daily Auto-Updates\n', '## 🔬 实测方法与每日自动更新\n'))
    add(T('- **Same brief, twice.** Each Skill is run on the same brief with the same model — once with the Skill, once without. '
          'The Skill is the only variable.\n'
          '- **Shown, not described.** Outputs are captured as screenshots and recordings (many motion pieces at 60fps) and placed '
          'side by side, without on the left and with on the right. That is what `▶ Preview` opens.\n'
          '- **Three outcomes.** *Worth installing*: held up best in testing. *Situational*: usable for the right brief, with the caveat '
          'spelled out. *Excluded*: listed above with the reason, never hidden.\n'
          '- **Stars and licenses** are the values recorded in the catalog for each upstream repository. `Custom` means a license file '
          'that is not a standard one, `—` means none was detected. The upstream LICENSE file is authoritative — re-check it before commercial use.\n'
          '- **Updated daily, by script.** [`scripts/generate_readme.py`](scripts/generate_readme.py) reads the live catalog behind '
          '[stringers.io/en/skills](%s), recomputes every number on this page, and rewrites both READMEs; '
          '[`scripts/sync_daily.sh`](scripts/sync_daily.sh) commits only when something changed. No row or count here is typed by hand, '
          'and the per-Skill index is published as [`data/catalog.json`](data/catalog.json).\n' % gallery,
          '- **同一份需求，跑两遍。** 每个 Skill 都用同一份需求、同一个模型各跑一遍：一遍装，一遍不装。唯一的变量就是这个 Skill。\n'
          '- **给你看，而不是讲给你听。** 成品以截图和录屏留存（不少动效按 60fps 录制），左边不装、右边装，并排对照。'
          '「▶ 预览」打开的就是这个。\n'
          '- **三种结论。** 「值得装」：实测中表现最站得住；「看场景备选」：对上需求能用，附加条件写明；'
          '「已排除」：连同原因一起公开在上面，不藏。\n'
          '- **Star 与协议** 取自目录里为每个上游仓库记录的值。「自定义」表示有协议文件但不是标准协议，「—」表示未检出。'
          '一切以上游仓库的 LICENSE 文件为准，商用前请自行复核。\n'
          '- **每天由脚本更新。** [`scripts/generate_readme.py`](scripts/generate_readme.py) 读取 [stringers.io/skills](%s) '
          '背后的线上目录，重算本页的每一个数字并重写中英两份 README；[`scripts/sync_daily.sh`](scripts/sync_daily.sh) '
          '只在内容有变化时提交。这里没有任何一行、任何一个数字是手写的，逐项索引公开在 [`data/catalog.json`](data/catalog.json)。\n' % gallery))
    add(T('```bash\n'
          'python3 scripts/generate_readme.py            # rebuild both READMEs from the live catalog\n'
          'python3 -m unittest discover -s tests         # offline unit tests\n'
          '```\n',
          '```bash\n'
          'python3 scripts/generate_readme.py            # 用线上目录重新生成两份 README\n'
          'python3 -m unittest discover -s tests         # 离线单测\n'
          '```\n'))
    add(T('Built or spotted a design Skill we have not tested yet? '
          '[Submit a Skill for daily testing](https://github.com/%s/issues/new?template=submit-skill.yml), '
          'or [open an issue](https://github.com/%s/issues) if a verdict looks out of date.\n' % (REPO, REPO),
          '自己写了或发现了我们还没测的设计 Skill？欢迎[提交 Skill 加入每日实测](https://github.com/%s/issues/new?template=submit-skill.yml)，'
          '或者[提 issue](https://github.com/%s/issues) 反馈过时结论。\n' % (REPO, REPO)))

    # License / footer
    add(T('## License\n', '## 许可\n'))
    add(T('[MIT](LICENSE) for this list, the generator and the built-in Skill. Each listed Skill keeps its own license — '
          'check the upstream repository before commercial use.\n',
          '本榜单、生成脚本与内置 Skill 以 [MIT](LICENSE) 发布。榜单里的每个 Skill 沿用各自的协议，商用前请查看上游仓库。\n'))
    add('---\n')
    add(T('<p align="center"><sub>Built by <a href="%s">Stringers</a> — we test design Skills so you don\'t have to.</sub></p>' % gallery,
          '<p align="center"><sub>由 <a href="%s">Stringers</a> 出品 —— 设计 Skill，我们替你先测一遍。</sub></p>' % gallery))
    return '\n'.join(out) + '\n'


# ── numbers that live in other files ───────────────────────────────────────────────────────────────────────

def sync_counts(text, lines, stats, rel):
    for line in lines:
        pattern = re.sub(r'\\\{(\w+)\\\}', r'(?P<\1>\\d+)', re.escape(line))
        found = re.findall(pattern, text)
        if len(found) != 1:
            raise SyncError('%s: expected exactly one "%s" (found %d) — update COUNT_LINES in %s'
                            % (rel, line, len(found), os.path.basename(__file__)))
        text = re.sub(pattern, lambda _m: line.format(**stats), text)
    return text


def check_skill_description(text, rel):
    match = re.search(r'(?m)^description: (".*")$', text)
    if match and len(json.loads(match.group(1)).encode('utf-8')) > 1024:
        raise SyncError('%s: description would exceed 1,024 bytes' % rel)


def write_if_changed(root, rel, text):
    path = os.path.join(root, rel)
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as f:
            if f.read() == text:
                return False
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    return True


# ── main ───────────────────────────────────────────────────────────────────────────────────────────────────

def generate(root, base_url, force=False):
    warnings = []
    cat = load_live(base_url)
    entries = build_entries(cat, warnings)
    stats = compute_stats(cat, entries)
    today = catalog_date(cat)[:10]
    declared = cat['en']['declared_total']
    if declared is not None and declared != stats['tested']:
        warnings.append('catalog says total_tested=%r but lists %d entries; using the listed count' % (declared, stats['tested']))

    previous = read_ledger(root)
    before = ((previous or {}).get('stats') or {}).get('tested')
    if stats['usable'] < 1 or (before and stats['tested'] < 0.9 * before and not force):
        raise SyncError('the live catalog shrank from %s to %d tested Skills; refusing to publish (use --force if this is real)'
                        % (before, stats['tested']))
    records = update_ledger(previous, entries, today, base_url)

    outputs = {README[lang]: render_readme(lang, entries, records, stats, today) for lang in ('en', 'zh')}
    if HAN_RE.search(outputs[README['en']]):
        raise SyncError('README.md would contain Chinese characters')
    outputs[LEDGER] = render_ledger(cat, stats, records, today)
    for rel, lines in COUNT_LINES.items():
        with open(os.path.join(root, rel), encoding='utf-8') as f:
            outputs[rel] = sync_counts(f.read(), lines, stats, rel)
        if rel.endswith('SKILL.md'):
            check_skill_description(outputs[rel], rel)
        else:
            json.loads(outputs[rel])
    changed = [rel for rel in sorted(outputs) if write_if_changed(root, rel, outputs[rel])]
    return stats, today, changed, warnings


def main(argv=None):
    parser = argparse.ArgumentParser(description='Regenerate the READMEs from the live stringers.io design-Skill catalog.')
    parser.add_argument('--base-url', default=SITE, help='origin to read the catalog from (default: %(default)s)')
    parser.add_argument('--root', default=ROOT, help='repository root to write into (default: this repository)')
    parser.add_argument('--force', action='store_true', help='publish even if the catalog shrank by more than 10%%')
    args = parser.parse_args(argv)
    try:
        stats, today, changed, warnings = generate(args.root, args.base_url.rstrip('/'), args.force)
    except SyncError as error:
        print('generate_readme: %s' % error, file=sys.stderr)
        return 1
    for warning in warnings:
        print('warning: ' + warning, file=sys.stderr)
    print('%(tested)d tested / %(usable)d usable / %(worth_installing)d worth installing / '
          '%(comparisons)d comparisons / %(excluded)d publicly excluded' % stats + ' · catalog %s' % today)
    print('changed: ' + (', '.join(changed) if changed else 'nothing'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
