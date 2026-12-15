"""Tests for the generated READMEs and for scripts/generate_readme.py. Standard library only.

Run:  python3 -m unittest discover -s tests
The generator is exercised offline against a small fixture site served from a local port.
Against production (optional, needs network):  FIND_DESIGN_SKILLS_LIVE=1 python3 -m unittest discover -s tests
"""
import ast
import functools
import http.server
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATOR = os.path.join(ROOT, 'scripts', 'generate_readme.py')
SYNC = os.path.join(ROOT, 'scripts', 'sync_daily.sh')
REPO = 'komako-workshop/awesome-tested-design-skills'
BASE = {'README.md': 'https://stringers.io/en/skills/', 'README.zh-CN.md': 'https://stringers.io/skills/'}
READMES = tuple(BASE)
PREVIEW_LABEL = {'README.md': '▶&nbsp;Preview', 'README.zh-CN.md': '▶&nbsp;预览'}   # renders as "▶ Preview", never wraps
SECTIONS = ('latest-additions', 'worth-installing', 'full-catalog', 'publicly-excluded', 'built-in-agent-skill', 'methodology')
CATEGORY_KEYS = ('ui-web', 'scroll-motion', '3d-webgl', 'video-remotion', 'slides-decks', 'diagrams-infographics',
                 'brand-posters', 'other')
# Han ideographs, kana and CJK-only punctuation: none of it may reach the English README.
CJK = re.compile(r'[⺀-⿟　-ヿ㐀-䶿一-鿿豈-﫿＀-￯]')
PREVIEW_LINK = re.compile(r'\[(▶&nbsp;[^\]]+)\]\(([^)\s]+)\)')
PREVIEW_URL = re.compile(r'^https://stringers\.io/(en/)?skills/#(compare|s)=([a-z0-9][a-z0-9._-]*)$')
IMAGE_HOSTS = ('https://img.shields.io/badge/', 'https://awesome.re/badge.svg',
               'https://github.com/%s/actions/workflows/ci.yml/badge.svg' % REPO)


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


def ledger():
    return json.loads(read('data', 'catalog.json'))


def section(text, anchor):
    """Markdown between `<a id="anchor">` and the next top-level section anchor."""
    start = text.index('<a id="%s"></a>' % anchor)
    ends = [text.find('<a id="%s"></a>' % other, start + 1) for other in SECTIONS if other != anchor]
    ends = [e for e in ends if e > start]
    return text[start:min(ends) if ends else len(text)]


def preview_slugs(markdown):
    return [PREVIEW_URL.match(url).group(3) for _label, url in PREVIEW_LINK.findall(markdown)]


def table_rows(markdown):
    return [line for line in markdown.splitlines() if line.startswith('|')]


def columns(row):
    return len(re.findall(r'(?<!\\)\|', row)) - 1


def load_generator():
    spec = importlib.util.spec_from_file_location('generate_readme', GENERATOR)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ── the committed READMEs ──────────────────────────────────────────────────────────────────────────────────

class TestCommittedReadmes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ledger()
        cls.stats = cls.data['stats']
        cls.live = {slug: rec for slug, rec in cls.data['skills'].items() if rec['status'] != 'gone'}
        cls.text = {name: read(name) for name in READMES}

    def slugs_with(self, status):
        return sorted(slug for slug, rec in self.live.items() if rec['status'] == status)

    def test_ledger_numbers_add_up(self):
        n = self.stats
        self.assertEqual(len(self.slugs_with('worth')), n['worth_installing'])
        self.assertEqual(len(self.slugs_with('worth')) + len(self.slugs_with('usable')), n['usable'])
        self.assertEqual(len(self.slugs_with('excluded')), n['excluded'])
        self.assertEqual(n['usable'] + n['excluded'], n['tested'])
        self.assertLessEqual(n['comparisons'], n['tested'])
        self.assertGreater(n['worth_installing'], 0)
        for slug, rec in self.data['skills'].items():
            self.assertRegex(slug, r'^[a-z0-9][a-z0-9._-]*$')
            self.assertIn(rec['status'], ('worth', 'usable', 'excluded', 'gone'), slug)
            self.assertIn(rec['category'], CATEGORY_KEYS, slug)
            self.assertRegex(rec['first_seen'], r'^\d{4}-\d{2}-\d{2}$', slug)
            self.assertLessEqual(rec['first_seen'], self.data['source']['updated_at'], slug)

    def test_sections_come_in_the_promised_order(self):
        for name, text in self.text.items():
            positions = [text.index('<a id="%s"></a>' % anchor) for anchor in ('contents',) + SECTIONS]
            self.assertEqual(positions, sorted(positions), name)
            self.assertEqual(text.count('# Awesome Tested Design Skills\n'), 1, name)
        en = self.text['README.md']
        for heading in ('## Contents', '## 🔥 Latest Additions', '## ⭐ Worth Installing', '## 📦 Full Catalog',
                        '## 🚫 Publicly Excluded', '## 🤖 Built-in Agent Skill', '## 🔬 Methodology & Daily Auto-Updates',
                        '## License'):
            self.assertEqual(en.count('\n%s\n' % heading), 1, heading)
        for title in ('UI & Web', 'Scroll & Motion', '3D & WebGL', 'Video & Remotion', 'Slides & Decks',
                      'Diagrams & Infographics', 'Brand & Posters'):
            self.assertRegex(en, r'\n### %s \(\d+\)\n' % re.escape(title))

    def test_hero_carries_the_pitch_badges_and_gallery_button(self):
        n = self.stats
        en = self.text['README.md']
        hero = en[:en.index('<a id="contents"></a>')]
        self.assertIn('**Stop installing blind from X hype threads.**', hero)
        self.assertIn('**with vs. without the Skill**', hero)
        self.assertIn('Updated automatically every day.', hero)
        self.assertIn('[![Awesome](https://awesome.re/badge.svg)](https://awesome.re)', hero)
        self.assertIn('[![%d+ tested · updated daily](' % n['tested'], hero)
        self.assertIn('[![%d with vs. without comparisons](' % n['comparisons'], hero)
        self.assertIn('[![%d publicly excluded](' % n['excluded'], hero)
        self.assertIn('[![License: MIT](', hero)
        self.assertIn('**English** · [Chinese](README.zh-CN.md)', hero)
        self.assertRegex(hero, r'\[!\[Browse the interactive video gallery\]\(https://img\.shields\.io/badge/[^)]*'
                               r'Browse%20Interactive%20Video%20Gallery[^)]*style=for-the-badge\)\]\(https://stringers\.io/en/skills/\)')
        self.assertIn('npx skills add %s\n' % REPO, hero)
        self.assertIn('**%d worth installing**' % n['worth_installing'], hero)
        self.assertIn('**%d with/without comparisons**' % n['comparisons'], hero)
        self.assertIn('Catalog last updated **%s**' % self.data['source']['updated_at'], hero)
        zh = self.text['README.zh-CN.md']
        self.assertIn('[English](README.md) · **中文**', zh)
        self.assertIn('**%d 项值得装**' % n['worth_installing'], zh)
        self.assertIn('榜单数据更新于 **%s**' % self.data['source']['updated_at'], zh)

    def test_every_in_page_link_has_an_anchor(self):
        for name, text in self.text.items():
            anchors = set(re.findall(r'<a id="([^"]+)"></a>', text))
            self.assertEqual(len(anchors), len(re.findall(r'<a id="([^"]+)"></a>', text)), name)   # no duplicate ids
            targets = set(re.findall(r'\]\(#([^)\s]+)\)', text)) | set(re.findall(r'href="#([^"]+)"', text))
            self.assertTrue(targets, name)
            self.assertEqual(targets - anchors, set(), name)

    def test_worth_installing_lists_every_pick_exactly_once(self):
        expected = self.slugs_with('worth')
        for name, text in self.text.items():
            listed = preview_slugs(section(text, 'worth-installing'))
            self.assertEqual(sorted(listed), expected, name)
            self.assertEqual(len(listed), self.stats['worth_installing'], name)

    def test_worth_installing_groups_match_the_ledger_categories(self):
        for name, text in self.text.items():
            body = section(text, 'worth-installing')
            seen = set()
            for key in CATEGORY_KEYS:
                marker = '<a id="worth-%s"></a>' % key
                expected = sorted(s for s in self.slugs_with('worth') if self.live[s]['category'] == key)
                if not expected:
                    self.assertNotIn(marker, body, name)
                    continue
                chunk = body[body.index(marker):].split('<a id="worth-', 2)[1]
                self.assertEqual(sorted(preview_slugs(chunk)), expected, '%s %s' % (name, key))
                self.assertRegex(chunk, r'\n### [^\n]+ \(%d\)\n' % len(expected))
                seen.update(expected)
            self.assertEqual(len(seen), self.stats['worth_installing'], name)

    def test_full_catalog_folds_every_other_usable_skill(self):
        expected = self.slugs_with('usable')
        for name, text in self.text.items():
            body = section(text, 'full-catalog')
            self.assertEqual(sorted(preview_slugs(body)), expected, name)
            self.assertEqual(body.count('<details>'), body.count('</details>'), name)
            self.assertEqual(body.count('<details>'), body.count('<summary>'), name)
            self.assertEqual(text.count('<details>'), body.count('<details>'), name)       # nothing else is folded
            for row in table_rows(body):                                                   # every table sits inside a fold
                self.assertIn('<details>', body[:body.index(row)], name)
            self.assertIn('**%d**' % (self.stats['usable'] - self.stats['worth_installing']), body, name)

    def test_excluded_list_is_published_in_full_with_reasons(self):
        expected = self.slugs_with('excluded')
        for name, text in self.text.items():
            body = section(text, 'publicly-excluded')
            self.assertEqual(sorted(preview_slugs(body)), expected, name)
            rows = [r for r in table_rows(body) if PREVIEW_LINK.search(r)]
            self.assertEqual(len(rows), self.stats['excluded'], name)
            for row in rows:
                cells = [c.strip() for c in re.split(r'(?<!\\)\|', row)[1:-1]]
                self.assertEqual(len(cells), 4, row)
                self.assertGreater(len(cells[2]), 10, row)                                 # a real reason, not a blank
            self.assertIn('**%d ' % self.stats['excluded'], body, name)

    def test_every_tested_skill_is_reachable_and_none_is_listed_under_two_verdicts(self):
        for name, text in self.text.items():
            body = ''.join(section(text, anchor) for anchor in ('worth-installing', 'full-catalog', 'publicly-excluded'))
            listed = preview_slugs(body)
            self.assertEqual(len(listed), len(set(listed)), name)
            self.assertEqual(sorted(listed), sorted(self.live), name)
            self.assertEqual(len(listed), self.stats['tested'], name)

    def test_latest_additions_show_the_newest_usable_entries(self):
        newest = max(rec['first_seen'] for rec in self.live.values())
        for name, text in self.text.items():
            body = section(text, 'latest-additions')
            rows = [r for r in table_rows(body) if PREVIEW_LINK.search(r)]
            self.assertTrue(1 <= len(rows) <= 12, name)
            for row in rows:
                slug = preview_slugs(row)[0]
                self.assertIn(self.live[slug]['status'], ('worth', 'usable'), slug)
                self.assertTrue(row.replace('&#8209;', '-').endswith('| %s |' % self.live[slug]['first_seen']), row)
                self.assertEqual(row.startswith('| ⭐ '), self.live[slug]['status'] == 'worth', row)
            self.assertIn('| %s |' % newest, rows[0].replace('&#8209;', '-'), name)

    def test_preview_links_are_well_formed_deep_links(self):
        for name, text in self.text.items():
            links = PREVIEW_LINK.findall(text)
            self.assertGreaterEqual(len(links), self.stats['tested'], name)
            paired = set()
            for label, url in links:
                self.assertEqual(label, PREVIEW_LABEL[name], url)
                match = PREVIEW_URL.match(url)
                self.assertIsNotNone(match, '%s: %s' % (name, url))
                self.assertTrue(url.startswith(BASE[name] + '#'), '%s: %s' % (name, url))
                self.assertIn(match.group(3), self.live, url)
                if match.group(2) == 'compare':
                    paired.add(match.group(3))
                    self.assertNotEqual(self.live[match.group(3)]['status'], 'excluded', url)
            self.assertLessEqual(len(paired), self.stats['comparisons'], name)
            self.assertGreater(len(paired), 0, name)
            # every "▶" on the page is one of these links: no half-built row slips through
            self.assertEqual(text.count('[▶'), len(links), name)

    def test_no_temporary_or_foreign_stringers_urls(self):
        for name, text in self.text.items():
            self.assertNotIn('/demo/', text, name)
            self.assertNotIn('beta-skills', text, name)
            for url in re.findall(r'https://stringers\.io[^\s`"<>)]*', text):
                self.assertTrue(url.startswith(BASE[name]), '%s: %s' % (name, url))

    def test_english_readme_has_no_chinese_left(self):
        text = self.text['README.md']
        hits = sorted({line[:120] for line in text.splitlines() if CJK.search(line)})
        self.assertEqual(hits, [])

    def test_chinese_readme_is_written_in_chinese(self):
        text = self.text['README.zh-CN.md']
        for heading in ('## 目录', '## 🔥 最近新测上榜', '## ⭐ 实测值得装', '## 📦 完整目录', '## 🚫 公开排雷',
                        '## 🤖 内置 Agent Skill', '## 🔬 实测方法与每日自动更新', '## 许可'):
            self.assertEqual(text.count('\n%s\n' % heading), 1, heading)
        rows = [r for r in table_rows(section(text, 'worth-installing')) if PREVIEW_LINK.search(r)]
        translated = sum(1 for r in rows if re.search(r'[一-鿿]', r))
        self.assertEqual(translated, len(rows))
        # a bold run that ends in full-width punctuation and runs straight into text does not render on GitHub
        self.assertIsNone(re.search(r'[。，！？；：]\*\*[一-鿿A-Za-z0-9]', text))

    def test_both_languages_list_the_same_skills_in_the_same_order(self):
        for anchor in ('latest-additions', 'worth-installing', 'full-catalog', 'publicly-excluded'):
            en, zh = (preview_slugs(section(self.text[name], anchor)) for name in READMES)
            self.assertEqual(en, zh, anchor)

    def test_tables_are_well_formed(self):
        for name, text in self.text.items():
            width, rows = None, 0
            for line in text.splitlines():
                if not line.startswith('|'):
                    width = None
                    continue
                self.assertTrue(line.endswith('|'), line[:80])
                if width is None:
                    width = columns(line)                       # header row sets the width for its table
                self.assertEqual(columns(line), width, '%s: %s' % (name, line[:100]))
                rows += 1
            self.assertGreater(rows, self.stats['tested'], name)
            self.assertNotRegex(text, r'(?m)^\|.*\$')            # "$" would start GitHub math mode inside a row

    def test_repo_links_point_at_github_repositories(self):
        for name, text in self.text.items():
            for row in table_rows(text):
                if not PREVIEW_LINK.search(row):
                    continue
                links = re.findall(r'\]\((https://github\.com/[^)\s]*)\)', row)
                self.assertLessEqual(len(links), 1, row[:100])
                for url in links:
                    self.assertRegex(url, r'^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')

    def test_no_broken_images(self):
        for name, text in self.text.items():
            images = re.findall(r'!\[[^\]]*\]\(([^)\s]+)\)', text) + re.findall(r'<img[^>]+src="([^"]+)"', text)
            self.assertGreaterEqual(len(images), 8, name)
            local = [src for src in images if not src.startswith('http')]
            self.assertEqual(sorted(local), ['assets/before-after-showcase.png', 'assets/hero-advisor-board.png'], name)
            for src in images:
                if src.startswith('http'):
                    self.assertTrue(src.startswith(IMAGE_HOSTS), '%s: %s' % (name, src))
                    self.assertNotRegex(src, r'[\s"<>]')
                    continue
                path = os.path.join(ROOT, src)
                self.assertTrue(os.path.isfile(path), src)
                with open(path, 'rb') as f:
                    head = f.read(24)
                self.assertEqual(head[:8], b'\x89PNG\r\n\x1a\n', src)
                self.assertGreater(struct.unpack('>II', head[16:24])[0], 1000, src)

    def test_readmes_stay_light_enough_for_github_to_render(self):
        for name, text in self.text.items():
            self.assertLess(len(text.encode('utf-8')), 400 * 1024, name)
            self.assertLess(max(len(line) for line in text.splitlines()), 1200, name)
            first_table = text.index('\n| ')
            self.assertLess(first_table, 12000, name)            # the hero stays short: lists start early

    def test_readmes_say_how_they_are_built(self):
        for name, text in self.text.items():
            self.assertTrue(text.startswith('<!-- Generated by scripts/generate_readme.py'), name)
            for rel in ('scripts/generate_readme.py', 'scripts/sync_daily.sh', 'data/catalog.json',
                        'skills/find-design-skills/SKILL.md', 'LICENSE'):
                self.assertIn('(%s)' % rel, text, '%s -> %s' % (name, rel))
                self.assertTrue(os.path.exists(os.path.join(ROOT, rel)), rel)
            self.assertIn('Stringers</a>', text, name)


# ── the generator and the daily sync script ────────────────────────────────────────────────────────────────

class TestGeneratorSource(unittest.TestCase):
    def test_uses_the_standard_library_only(self):
        tree = ast.parse(read('scripts', 'generate_readme.py'))
        modules = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                modules.add((node.module or '').split('.')[0])
        self.assertEqual(modules - {'argparse', 'json', 'os', 're', 'sys', 'urllib'}, set())

    def test_no_catalog_file_name_or_date_is_typed_into_the_generator(self):
        # That the numbers and rows come from the data is proven end to end in TestGeneratorEndToEnd.
        source = read('scripts', 'generate_readme.py')
        self.assertNotRegex(source, r'(catalog-(en|zh)|app)\.[0-9a-f]{6,}\.js')   # hashed file names are discovered
        self.assertNotRegex(source, r'20\d\d-\d\d-\d\d')                          # dates come from the catalog
        self.assertNotRegex(source, r'\b(datetime|time|random)\b')                 # no clock, no randomness

    def test_helpers(self):
        g = load_generator()
        self.assertEqual(g.stars(999), '999')
        self.assertEqual(g.stars(1000), '1.0k')
        self.assertEqual(g.stars(207234), '207.2k')
        self.assertEqual(g.cell('a|b *c* <d> $5 [x]'), 'a\\|b \\*c\\* &lt;d&gt; &#36;5 \\[x\\]')
        self.assertEqual(g.preview_url({'slug': 'x-1', 'paired': True}, 'en'), 'https://stringers.io/en/skills/#compare=x-1')
        self.assertEqual(g.preview_url({'slug': 'x-1', 'paired': False}, 'zh'), 'https://stringers.io/skills/#s=x-1')
        self.assertEqual(g.halfwidth('Kage（build-worlds）'), 'Kage (build-worlds)')

    def test_takeaway_is_one_clean_line(self):
        g = load_generator()
        text = 'With vs. without are two different things: it draws scenes in code and looks great. It needs a paid account.'
        self.assertEqual(g.takeaway(text, 'en', 'featured'),
                         'With vs. without are two different things: it draws scenes in code and looks great.')
        self.assertEqual(g.takeaway('Worth installing. Websites and decks all come out clearly better than the bare model.', 'en', 'featured'),
                         'Worth installing. Websites and decks all come out clearly better than the bare model.')
        long = 'word ' * 80 + 'end.'
        cut = g.takeaway(long, 'en', 'catalog')
        self.assertLessEqual(len(cut), 130)
        self.assertTrue(cut.endswith('word…'), cut)
        self.assertEqual(g.takeaway('做品牌官网的滚动落地页值得装：分层首屏、手机单独构图；代价是生成慢一倍。', 'zh', 'featured'),
                         '做品牌官网的滚动落地页值得装：分层首屏、手机单独构图')
        self.assertLessEqual(len(g.takeaway('字' * 300, 'zh', 'catalog')), 56)

    def test_categories(self):
        g = load_generator()
        item = lambda cat, medium, name='x': {'slug': 'x', 'name': name, 'cat': cat, 'medium': medium}
        self.assertEqual(g.categorize(item('UI', ['web'])), 'ui-web')
        self.assertEqual(g.categorize(item('动效', ['web', 'motion'])), 'scroll-motion')
        self.assertEqual(g.categorize(item('动效', ['web', '3d'])), '3d-webgl')
        self.assertEqual(g.categorize(item('视频', ['video', '3d'])), 'video-remotion')
        self.assertEqual(g.categorize(item('平面', ['slides'], 'Pitch deck maker')), 'slides-decks')
        self.assertEqual(g.categorize(item('平面', ['graphic'], 'Architecture diagram kit')), 'diagrams-infographics')
        self.assertEqual(g.categorize(item('平面', ['graphic'], 'Poster art director')), 'brand-posters')
        self.assertEqual(g.categorize(item('平面', ['graphic'], 'Paper fitter')), 'other')
        self.assertEqual(g.categorize(item('something new', ['web'])), 'other')
        self.assertEqual(tuple(g.CATEGORY_KEYS), CATEGORY_KEYS)


@unittest.skipUnless(shutil.which('bash'), 'needs bash')
class TestSyncScript(unittest.TestCase):
    def setUp(self):
        self.text = read('scripts', 'sync_daily.sh')

    def test_is_an_executable_valid_bash_script(self):
        self.assertTrue(self.text.startswith('#!/usr/bin/env bash\n'))
        self.assertTrue(os.access(SYNC, os.X_OK))
        self.assertEqual(subprocess.run(['bash', '-n', SYNC], capture_output=True).returncode, 0)
        self.assertIn('set -euo pipefail', self.text)

    def test_pulls_regenerates_tests_then_commits_only_real_changes(self):
        steps = ('git fetch --quiet origin "$BRANCH"', 'git merge --quiet --ff-only "origin/$BRANCH"',
                 'python3 scripts/generate_readme.py', 'python3 -m unittest discover -s tests',
                 'git diff --cached --quiet', 'commit --quiet -m "docs: daily sync awesome tested design skills (${TESTED} tested)"',
                 'git push --quiet origin "HEAD:$BRANCH"')
        positions = [self.text.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('BRANCH=main', self.text)
        self.assertNotRegex(self.text, r'--force|\s-f\b|reset --hard|git add (-A|\.|--all)|rm -rf')

    def test_commits_only_the_generated_files(self):
        listed = re.search(r'GENERATED=\((.*?)\)', self.text, re.S).group(1).split()
        g = load_generator()
        written = set(g.README.values()) | {g.LEDGER} | set(g.COUNT_LINES)
        self.assertEqual(sorted(listed), sorted(p.replace(os.sep, '/') for p in written))
        for rel in listed:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, rel)), rel)


# ── the generator, end to end, against a fixture site ──────────────────────────────────────────────────────

def skill(slug, cat='UI', medium=('web',), worth=True, stars=100, **extra):
    """One catalog entry in both languages: {'en': {...}, 'zh': {...}}."""
    base = {'slug': slug, 'native_name': slug, 'repo': 'owner/' + slug, 'stars': stars, 'cat': cat,
            'medium': list(medium), 'badge': '值得装' if worth else '看场景备选', 'license': 'MIT', 'flags': []}
    en = dict(base, name='Skill ' + slug, title=slug + ': tested', intro='A fixture skill.',
              verdict='With %s installed the page looks clearly better than the bare model. It is slower.' % slug)
    zh = dict(base, name='技能 ' + slug, title=slug + ' 实测', intro='一个夹具技能。',
              verdict='装上 %s 之后页面明显比裸模型好看；代价是更慢。' % slug)
    for key, value in extra.items():
        lang, _sep, field = key.partition('_')
        (en if lang == 'en' else zh)[field] = value
    return {'en': en, 'zh': zh}


def excluded(slug, stars=500):
    item = skill(slug, worth=False, stars=stars)
    item['en']['mine_reason'] = 'Output is no different from the bare model, so %s was dropped' % slug
    item['zh']['mine_reason'] = '成品与裸模型几乎一样，%s 被排除' % slug
    return item


class Site:
    """A throwaway copy of the public site layout, served from 127.0.0.1 on a free port."""

    def __init__(self, test):
        self.dir = tempfile.mkdtemp()
        test.addCleanup(shutil.rmtree, self.dir, True)
        handler = functools.partial(QuietHandler, directory=self.dir)
        self.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        test.addCleanup(self.server.server_close)
        test.addCleanup(self.server.shutdown)
        self.url = 'http://127.0.0.1:%d' % self.server.server_address[1]

    def write(self, rel, text):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)

    def publish(self, skills, mined, updated_at, tag, pairs=None, app='u.get(\'compare\');u.get("s")', zh_skills=None):
        """Deploy a catalog: new hashed file names, like a real release."""
        pairs = [s['en']['slug'] for s in skills] if pairs is None else pairs
        for lang, group in (('en', skills), ('zh', skills if zh_skills is None else zh_skills)):
            boot = {'schema_version': '2.0', 'updated_at': updated_at, 'total_tested': len(skills) + len(mined),
                    'skills': [s[lang] for s in group], 'mined': [s[lang] for s in mined]}
            self.write('skills/data/catalog-%s.%s.js' % (lang, tag),
                       '/* catalog */\nconst CUR={};\nconst LITE={};\nconst PAIRS=%s;\nconst SKILLS_BOOT=%s;\n'
                       % (json.dumps({slug: {'name': slug} for slug in pairs}), json.dumps(boot, ensure_ascii=False)))
        self.write('skills/data/app.%s.js' % tag, 'const u=new URLSearchParams(location.hash.slice(1));' + app)
        self.write('skills/data/app-en.%s.js' % tag, '/* labels */')
        self.write('skills/index.html', '<html lang="zh"><script src="./data/catalog-zh.%s.js"></script>'
                                        '<script src="./data/app.%s.js"></script></html>' % (tag, tag))
        self.write('en/skills/index.html', '<html lang="en"><script src="/skills/data/catalog-en.%s.js"></script>'
                                           '<script src="/skills/data/app.%s.js"></script>'
                                           '<script src="/skills/data/app-en.%s.js"></script></html>' % (tag, tag, tag))

    def publish_reports_index(self, slugs, updated_at):
        self.write('skills/reports/index.json', json.dumps({'updated_at': updated_at, 'skills': [{'slug': s} for s in slugs]}))


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class TestGeneratorEndToEnd(unittest.TestCase):
    SEEDED = ('skills/find-design-skills/SKILL.md', '.claude-plugin/plugin.json', '.claude-plugin/marketplace.json')

    def setUp(self):
        self.site = Site(self)
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel in self.SEEDED:                                  # a fresh checkout without READMEs or a ledger
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.root, rel))
        self.skills = [
            skill('alpha-ui', stars=52000),
            skill('beta-dash', worth=False, stars=900),
            skill('scroll-kit', cat='动效', medium=('web', 'motion'), stars=6300),
            skill('gl-scenes', cat='动效', medium=('web', '3d'), stars=120),
            skill('promo-film', cat='视频', medium=('video', 'motion'), stars=3100),
            skill('deck-maker', cat='平面', medium=('slides',), stars=80, en_name='Pitch deck maker'),
            skill('arch-diagrams', cat='平面', medium=('graphic',), stars=77, en_name='Architecture diagram kit'),
            skill('poster-lab', cat='平面', medium=('graphic',), worth=False, stars=45, en_name='Poster lab'),
            skill('odd-one', cat='平面', medium=('graphic',), worth=False, stars=5, en_name='Paper fitter'),
        ]
        self.mined = [excluded('hyped-prompts', 7700), excluded('dead-kit', 12)]
        self.pairs = [s['en']['slug'] for s in self.skills if s['en']['slug'] != 'gl-scenes']
        self.site.publish(self.skills, self.mined, '2026-01-10T08:00:00Z', 'aaaaaa01', self.pairs)
        self.site.publish_reports_index([s['en']['slug'] for s in self.skills[:7]] + ['hyped-prompts'], '2026-01-07T00:00:00Z')

    def run_generator(self, *args):
        return subprocess.run([sys.executable, GENERATOR, '--root', self.root, '--base-url', self.site.url] + list(args),
                              capture_output=True, text=True)

    def out(self, rel):
        with open(os.path.join(self.root, rel), encoding='utf-8') as f:
            return f.read()

    def snapshot(self):
        return {rel: self.out(rel) for rel in ('README.md', 'README.zh-CN.md', 'data/catalog.json') + self.SEEDED}

    def generate(self, *args):
        result = self.run_generator(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def test_first_run_builds_everything_from_the_site(self):
        result = self.generate()
        self.assertIn('11 tested / 9 usable / 6 worth installing / 8 comparisons / 2 publicly excluded · catalog 2026-01-10', result.stdout)
        data = json.loads(self.out('data/catalog.json'))
        self.assertEqual(data['stats'], {'tested': 11, 'usable': 9, 'worth_installing': 6, 'comparisons': 8, 'excluded': 2})
        self.assertEqual(data['source']['catalog_en'], 'catalog-en.aaaaaa01.js')
        self.assertEqual(data['source']['catalog_zh'], 'catalog-zh.aaaaaa01.js')
        self.assertEqual({s: r['category'] for s, r in data['skills'].items()}, {
            'alpha-ui': 'ui-web', 'beta-dash': 'ui-web', 'scroll-kit': 'scroll-motion', 'gl-scenes': '3d-webgl',
            'promo-film': 'video-remotion', 'deck-maker': 'slides-decks', 'arch-diagrams': 'diagrams-infographics',
            'poster-lab': 'brand-posters', 'odd-one': 'other', 'hyped-prompts': 'ui-web', 'dead-kit': 'ui-web'})
        en, zh = self.out('README.md'), self.out('README.zh-CN.md')
        self.assertIn('**11 open-source design Skills tested side-by-side**', en)
        self.assertIn('**9 curated cards** · **6 worth installing** · **8 with/without comparisons** · **2 publicly excluded**', en)
        self.assertIn('| [Skill alpha-ui](https://github.com/owner/alpha-ui) | 52.0k | MIT | With alpha-ui installed the page looks '
                      'clearly better than the bare model. | [▶&nbsp;Preview](https://stringers.io/en/skills/#compare=alpha-ui) |', en)
        self.assertIn('| [技能 alpha-ui](https://github.com/owner/alpha-ui) | 52.0k | MIT | 装上 alpha-ui 之后页面明显比裸模型好看 | '
                      '[▶&nbsp;预览](https://stringers.io/skills/#compare=alpha-ui) |', zh)
        self.assertIsNone(CJK.search(en))
        self.assertNotIn(self.site.url, en + zh + self.out('data/catalog.json'))       # only public links are written

    def test_deep_link_kind_follows_the_comparison_data(self):
        self.generate()
        en = self.out('README.md')
        self.assertIn('(https://stringers.io/en/skills/#s=gl-scenes)', en)             # tested, but no with/without pair
        self.assertNotIn('#compare=gl-scenes', en)
        self.assertIn('(https://stringers.io/en/skills/#s=hyped-prompts)', en)         # excluded entries open the detail view
        self.assertIn('(https://stringers.io/en/skills/#compare=odd-one)', en)

    def test_sections_hold_the_right_entries(self):
        self.generate()
        en = self.out('README.md')
        worth = section(en, 'worth-installing')
        self.assertEqual(sorted(preview_slugs(worth)), ['alpha-ui', 'arch-diagrams', 'deck-maker', 'gl-scenes', 'promo-film', 'scroll-kit'])
        self.assertEqual(sorted(preview_slugs(section(en, 'full-catalog'))), ['beta-dash', 'odd-one', 'poster-lab'])
        dropped = section(en, 'publicly-excluded')
        self.assertEqual(preview_slugs(dropped), ['hyped-prompts', 'dead-kit'])        # most-starred first
        self.assertIn('Output is no different from the bare model, so hyped-prompts was dropped', dropped)
        self.assertIn('1 of them has 400★ or more, and the most-starred one, Skill hyped-prompts, has 7.7k★', dropped)
        self.assertIn('<summary><b>Other</b> · 1 more</summary>', en)
        self.assertNotIn('<a id="worth-other"></a>', en)                                # empty groups are left out
        self.assertNotIn('(#worth-other)', en)

    def test_first_run_seeds_first_seen_from_the_older_reports_index(self):
        self.generate()
        seen = {s: r['first_seen'] for s, r in json.loads(self.out('data/catalog.json'))['skills'].items()}
        self.assertEqual(seen['alpha-ui'], '2026-01-07')
        self.assertEqual(seen['hyped-prompts'], '2026-01-07')
        self.assertEqual({s for s, d in seen.items() if d == '2026-01-10'}, {'poster-lab', 'odd-one', 'dead-kit'})
        latest = section(self.out('README.md'), 'latest-additions')
        self.assertIn('**2 Skills passed testing and joined the list with the 2026-01-10 update.**', latest)
        self.assertIn('The same batch also sent 1 project to the [excluded list](#publicly-excluded).', latest)
        self.assertEqual(preview_slugs(latest)[:2], ['poster-lab', 'odd-one'])

    def test_first_run_without_a_reports_index_still_works(self):
        os.remove(os.path.join(self.site.dir, 'skills', 'reports', 'index.json'))
        result = self.generate()
        self.assertIn('ledger seeded with one date', result.stderr)
        seen = {r['first_seen'] for r in json.loads(self.out('data/catalog.json'))['skills'].values()}
        self.assertEqual(seen, {'2026-01-10'})
        self.assertIn('This list was first synced on 2026-01-10', self.out('README.md'))

    def test_second_run_changes_nothing(self):
        self.generate()
        before = self.snapshot()
        stamps = {rel: os.stat(os.path.join(self.root, rel)).st_mtime_ns for rel in before}
        result = self.generate()
        self.assertIn('changed: nothing', result.stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({rel: os.stat(os.path.join(self.root, rel)).st_mtime_ns for rel in before}, stamps)

    def test_numbers_elsewhere_in_the_repo_follow_the_catalog(self):
        self.generate()
        skill_md = self.out('skills/find-design-skills/SKILL.md')
        for needle in ('Backed by 11 Skills tested with vs. without on the same brief (9 cards, 2 excluded)',
                       '**11 open-source design Skills, each run on the same brief with and without the Skill**: '
                       '9 recommendable test cards plus a 2-entry excluded list',
                       '# expect 9', '`cards/<slug>.md` (9 cards)', '(the 2 excluded Skills)', 'never one of the 2 in `excluded.md`'):
            self.assertIn(needle, skill_md, needle)
        original = read('skills', 'find-design-skills', 'SKILL.md')
        self.assertEqual(re.sub(r'\d+', '#', skill_md), re.sub(r'\d+', '#', original))  # nothing but numbers moved
        plugin = json.loads(self.out('.claude-plugin/plugin.json'))
        market = json.loads(self.out('.claude-plugin/marketplace.json'))
        self.assertIn('shortlist 11 tested open-source design Skills', plugin['description'])
        self.assertIn('shortlists 11 tested open-source design Skills', market['description'])
        self.assertIn('shortlist 11 tested open-source design Skills', market['plugins'][0]['description'])

    def test_a_daily_release_adds_the_new_skill_and_keeps_old_dates(self):
        self.generate()
        before = json.loads(self.out('data/catalog.json'))['skills']
        self.skills.insert(0, skill('fresh-motion', cat='动效', medium=('web', 'motion'), stars=3))
        self.site.publish(self.skills, self.mined, '2026-01-11T09:30:00Z', 'bbbbbb02', self.pairs + ['fresh-motion'])
        result = self.generate()
        self.assertIn('12 tested / 10 usable / 7 worth installing / 9 comparisons / 2 publicly excluded · catalog 2026-01-11', result.stdout)
        data = json.loads(self.out('data/catalog.json'))
        self.assertEqual(data['source']['catalog_en'], 'catalog-en.bbbbbb02.js')         # the new hashed file was discovered
        self.assertEqual(data['skills']['fresh-motion'], {'category': 'scroll-motion', 'first_seen': '2026-01-11', 'status': 'worth'})
        for slug, record in before.items():
            self.assertEqual(data['skills'][slug], record, slug)
        en = self.out('README.md')
        latest = section(en, 'latest-additions')
        self.assertIn('**1 Skill passed testing and joined the list with the 2026-01-11 update.**', latest)
        rows = [r for r in table_rows(latest) if PREVIEW_LINK.search(r)]
        self.assertTrue(rows[0].startswith('| ⭐ [Skill fresh-motion](https://github.com/owner/fresh-motion) | Scroll & Motion | 3 |'), rows[0])
        self.assertTrue(rows[0].endswith('| 2026&#8209;01&#8209;11 |'))
        self.assertEqual(preview_slugs(latest)[:3], ['fresh-motion', 'poster-lab', 'odd-one'])   # older batches fill the block
        self.assertIn('**12 open-source design Skills tested side-by-side**', en)
        self.assertIn('Catalog last updated **2026-01-11**', en)
        self.assertIn('Backed by 12 Skills tested', self.out('skills/find-design-skills/SKILL.md'))
        self.assertIn('changed: nothing', self.generate().stdout)

    def test_a_verdict_flip_and_a_removal_are_followed(self):
        self.generate()
        self.skills = [s for s in self.skills if s['en']['slug'] != 'odd-one']
        for item in self.skills[1].values():
            item['badge'] = '值得装'                              # beta-dash is promoted
        self.site.publish(self.skills, self.mined, '2026-01-12T00:00:00Z', 'cccccc03', self.pairs)
        self.generate()
        data = json.loads(self.out('data/catalog.json'))
        self.assertEqual(data['skills']['beta-dash']['status'], 'worth')
        self.assertEqual(data['skills']['odd-one'], {'category': 'other', 'first_seen': '2026-01-10', 'status': 'gone'})
        self.assertEqual(data['stats']['tested'], 10)
        en = self.out('README.md')
        self.assertIn('beta-dash', section(en, 'worth-installing'))
        self.assertNotIn('odd-one', en)
        self.skills.append(skill('odd-one', cat='平面', medium=('graphic',), worth=False, en_name='Paper fitter'))
        self.site.publish(self.skills, self.mined, '2026-01-13T00:00:00Z', 'dddddd04', self.pairs)
        self.generate()                                          # it comes back: it is not "new" again
        self.assertEqual(json.loads(self.out('data/catalog.json'))['skills']['odd-one']['first_seen'], '2026-01-10')

    def test_untranslated_english_fields_never_leak_chinese(self):
        self.skills.append(skill('zh-leak', stars=10, en_name='中文名字', en_verdict='这条结论还没有翻译。'))
        self.mined.append(excluded('zh-dud'))
        self.mined[-1]['en']['mine_reason'] = '排除原因没有翻译'
        self.site.publish(self.skills, self.mined, '2026-01-10T08:00:00Z', 'aaaaaa01')
        result = self.generate()
        self.assertIn('zh-leak: English `name` is not translated', result.stderr)
        en = self.out('README.md')
        self.assertIsNone(CJK.search(en))
        self.assertIn('| [zh-leak](https://github.com/owner/zh-leak) | 10 | MIT | A fixture skill. |', en)
        self.assertIn('技能 zh-leak', self.out('README.zh-CN.md'))

    def test_markup_in_catalog_text_cannot_break_a_table(self):
        self.skills.append(skill('risky', stars=1, en_name='Risky | *kit* <b>x</b> [y]',
                                 en_verdict='Costs $5 | per run and <script>alert(1)</script> renders `code` fine here. Next.',
                                 zh_verdict='每次 $5 | 还带 <b>标签</b> 和 [链接]，这样写也不能把表格弄坏；后半句。'))
        self.site.publish(self.skills, self.mined, '2026-01-10T08:00:00Z', 'aaaaaa01')
        self.generate()
        for name in READMES:
            text = self.out(name)
            row = next(line for line in text.splitlines() if line.startswith('|') and '=risky)' in line and '| MIT |' in line)
            self.assertEqual(columns(row), 5, row)
            self.assertNotIn('<script>', text)
            self.assertNotIn('<b>x</b>', text)
            self.assertNotIn('$5', row)
            self.assertIn('&#36;5', row)

    def test_license_labels(self):
        self.skills.append(skill('no-license', en_license='', zh_license=''))
        self.skills.append(skill('odd-license', en_license='NOASSERTION', zh_license='NOASSERTION'))
        self.site.publish(self.skills, self.mined, '2026-01-10T08:00:00Z', 'aaaaaa01')
        self.generate()
        en, zh = self.out('README.md'), self.out('README.zh-CN.md')
        self.assertRegex(en, r'\| 100 \| — \| [^|]+\| \[▶&nbsp;Preview\]\([^)]*=no-license\)')
        self.assertRegex(en, r'\| 100 \| Custom \| [^|]+\| \[▶&nbsp;Preview\]\([^)]*=odd-license\)')
        self.assertRegex(zh, r'\| 100 \| 自定义 \| [^|]+\| \[▶&nbsp;预览\]\([^)]*=odd-license\)')

    def refuse(self, expected, *args):
        before = self.snapshot()
        result = self.run_generator(*args)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn(expected, result.stderr)
        self.assertEqual(self.snapshot(), before)                # a failed sync leaves every file as it was

    def test_refuses_when_the_gallery_drops_the_deep_links(self):
        self.generate()
        self.site.publish(self.skills, self.mined, '2026-01-11T00:00:00Z', 'eeeeee05', self.pairs, app='u.get("s")')
        self.refuse('no longer reads the #compare=<slug> deep link')

    def test_refuses_a_half_deployed_site(self):
        self.generate()
        self.site.publish(self.skills, self.mined, '2026-01-11T00:00:00Z', 'eeeeee05', self.pairs, zh_skills=self.skills[:-1])
        self.refuse('list different skills')

    def test_refuses_a_catalog_that_suddenly_shrank(self):
        self.generate()
        self.site.publish(self.skills[:4], self.mined, '2026-01-11T00:00:00Z', 'eeeeee05', self.pairs[:3])
        self.refuse('shrank from 11 to 6 tested Skills')
        self.generate('--force')
        self.assertEqual(json.loads(self.out('data/catalog.json'))['stats']['tested'], 6)

    def test_refuses_when_the_site_is_unreachable_or_broken(self):
        self.generate()
        os.remove(os.path.join(self.site.dir, 'skills', 'data', 'catalog-en.aaaaaa01.js'))
        self.refuse('could not fetch')
        self.site.write('en/skills/index.html', '<html>maintenance</html>')
        self.refuse('no longer loads catalog-en.<hash>.js')
        self.site.publish(self.skills, self.mined, '2026-01-11T00:00:00Z', 'eeeeee05', self.pairs)
        self.site.write('skills/data/catalog-zh.eeeeee05.js', 'const SKILLS_BOOT={"skills":[{"slug":"../x"}],"mined":[]};\nconst PAIRS={};\n')
        self.refuse('unusable slug')

    def test_refuses_when_a_synced_number_line_went_missing(self):
        path = os.path.join(self.root, 'skills', 'find-design-skills', 'SKILL.md')
        with open(path, encoding='utf-8') as f:
            text = f.read()
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text.replace('# expect ', '# should be '))
        result = self.run_generator()
        self.assertEqual(result.returncode, 1)
        self.assertIn('expected exactly one "# expect {usable}"', result.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'README.md')))


@unittest.skipUnless(os.environ.get('FIND_DESIGN_SKILLS_LIVE') == '1', 'set FIND_DESIGN_SKILLS_LIVE=1 to run the generator against production')
class TestGeneratorLive(unittest.TestCase):
    """The real generator against the real site, in a scratch copy of this repo (network)."""

    def test_production_run_is_idempotent_and_keeps_the_ledger_dates(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        shutil.copytree(ROOT, os.path.join(root, 'repo'), ignore=shutil.ignore_patterns('.git', '__pycache__', 'node_modules'))
        root = os.path.join(root, 'repo')
        run = lambda: subprocess.run([sys.executable, GENERATOR, '--root', root], capture_output=True, text=True)
        first = run()
        self.assertEqual(first.returncode, 0, first.stderr)
        second = run()
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn('changed: nothing', second.stdout)
        with open(os.path.join(root, 'data', 'catalog.json'), encoding='utf-8') as f:
            after = json.load(f)
        committed = ledger()
        self.assertGreaterEqual(after['stats']['tested'], 0.9 * committed['stats']['tested'])
        for slug, record in committed['skills'].items():
            self.assertEqual(after['skills'][slug]['first_seen'], record['first_seen'], slug)


if __name__ == '__main__':
    unittest.main()
