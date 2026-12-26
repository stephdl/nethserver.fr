#!/usr/bin/env python3
"""Tests of the checker, on small sites. No Hugo and no browser needed."""
import tempfile, unittest
from pathlib import Path

from check import check

ROOT = 'https://www.nethserver.fr/'
SUB = 'https://exemple.test/a/b/'


def faults(files, base=ROOT):
    with tempfile.TemporaryDirectory() as temp:
        for name, text in files.items():
            path = Path(temp, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return check(temp, base)


class CheckTest(unittest.TestCase):
    def assert_fault(self, files, expected, base=ROOT):
        self.assertEqual(faults(files, base), [expected])

    def assert_ok(self, files, base=ROOT):
        self.assertEqual(faults(files, base), [])

    def test_valid_site(self):
        for base, path in ((ROOT, '/'), (SUB, '/a/b/')):
            with self.subTest(base):
                self.assert_ok({
                    'index.html': f'<link rel="stylesheet" href="{path}css/site.css">'
                                  f'<a href="{path}apps/#list">x</a> <a href="apps/">y</a> <a href="{base}apps/">z</a>'
                                  f'<img src="{path}icon.svg" alt="x">',
                    'apps/index.html': f'<h1 id="list">x</h1><a href="{path}">home</a> <a href="../">home</a>',
                    'css/site.css': 'a { background: url(../icon.svg) }',
                    'icon.svg': '<svg/>',
                }, base)

    def test_missing_page_file_and_slash(self):
        for tag, expected in (
            ('<a href="/instaler/">x</a>', 'broken link: /instaler/'),
            ('<img src="/no.png" alt="">', 'broken link: /no.png'),
            ('<a href="/apps">x</a>', 'final / is missing: /apps'),
        ):
            with self.subTest(tag):
                self.assert_fault({'index.html': tag, 'apps/index.html': ''}, f'index.html: {expected}')

    def test_anchors(self):
        self.assert_fault({'index.html': '<a href="#no">x</a>'}, 'index.html: missing anchor: #no')
        self.assert_fault({'index.html': '<a href="/apps/#no">x</a>', 'apps/index.html': ''},
                          'index.html: missing anchor: /apps/#no')
        self.assert_ok({'index.html': '<a href="/apps/#d%C3%A9p%C3%B4ts">x</a><a href="#été">y</a><p id="été">',
                        'apps/index.html': '<p id="dépôts">'})

    def test_leaves_the_site(self):
        self.assert_fault({'index.html': '<a href="/installer/">x</a>', 'installer/index.html': ''},
                          'index.html: link leaves the site folder /a/b/: /installer/', SUB)
        self.assert_fault({'index.html': f'<a href="{ROOT}no/">x</a>'}, f'index.html: broken link: {ROOT}no/')

    def test_404_page(self):
        self.assert_fault({'index.html': '', '404.html': '<a href="index.html">x</a>'},
                          '404.html: broken link: index.html')
        self.assert_ok({'404.html': '<a href="#contenu">x</a><main id="contenu">'})

    def test_images(self):
        self.assert_fault({'index.html': '<img src="/i.png">', 'i.png': ''},
                          'index.html: image without alt text: /i.png')
        self.assert_ok({'index.html': '<img src="/i.png" alt="">', 'i.png': ''})
        self.assert_fault({'index.html': '<svg role="img" viewBox="0 0 1 1"></svg>'},
                          'index.html: svg image without a name: <svg viewbox="0 0 1 1">')

    def test_outside_resources(self):
        far = 'https://cdn.test/x'
        for tag in (
            f'<script src="{far}"></script>',
            f'<img src="{far}" alt="">',
            f'<link rel="stylesheet" href="{far}">',
            f'<link rel="alternate stylesheet" href="{far}">',
            f'<link rel="icon" href="{far}">',
            f'<img src="/i.png" srcset="/i.png 1x, {far} 2x" alt="">',
            f'<iframe src="{far}"></iframe>',
            f'<svg><use href="{far}"/></svg>',
            '<script src="//cdn.test/x"></script>',
        ):
            with self.subTest(tag):
                found = faults({'index.html': tag, 'i.png': ''})
                self.assertEqual(len(found), 1, found)
                self.assertIn('index.html: resource from another site: ', found[0])
                self.assertIn('//cdn.test/x', found[0])

    def test_css(self):
        far = 'https://cdn.test/x'
        for css in (f'@import "{far}";', f'@import url({far});', f'a{{b:url("{far}")}}',
                    f"a{{b:url('{far}')}}", f'a{{b:url( {far} )}}'):
            with self.subTest(css):
                self.assert_fault({'index.html': '', 'css/s.css': css},
                                  f'css/s.css: resource from another site: {far}')
        self.assert_ok({'index.html': '', 's.css': f'/* url({far})\n@import "{far}"; */'})

    def test_inline_style_and_base(self):
        self.assert_fault({'index.html': '<style></style>'}, 'index.html: style element is not allowed: <style>')
        self.assert_fault({'index.html': '<p style="a:b">'},
                          'index.html: style attribute is not allowed: <p style="a:b">')
        self.assert_fault({'index.html': '<base href="/x/">'}, 'index.html: base element is not allowed: /x/')

    def test_outside_links_pass(self):
        self.assert_ok({'index.html': '<a href="https://cdn.test/">x</a><a href="mailto:a@cdn.test">y</a>'
                                      '<link rel="canonical" href="https://cdn.test/">'})

    def test_home_without_final_slash(self):
        home = ROOT.rstrip('/')
        self.assert_ok({'index.html': f'<a href="{home}">x</a><link rel="canonical" href="{home}">'})

    def test_http_and_https_are_the_site(self):
        self.assert_ok({'index.html': '<a href="http://www.nethserver.fr/">x</a>'
                                      '<a href="https://nethserver.fr/no/">without www is another site</a>'})
        for url in ('http://www.nethserver.fr/no/', 'https://WWW.nethserver.fr/no/'):
            with self.subTest(url):
                self.assert_fault({'index.html': f'<a href="{url}">x</a>'}, f'index.html: broken link: {url}')

    def test_empty_address(self):
        for tag, name in (('<img src="" alt="x">', 'img'), ('<script src=" "></script>', 'script'),
                          ('<img srcset="" alt="x">', 'img'), ('<link rel="canonical" href="">', 'link')):
            with self.subTest(tag):
                self.assert_fault({'index.html': tag}, f'index.html: empty address: <{name}>')
        self.assert_ok({'index.html': '<a href="">x</a><area href=""><form action=""></form>'})

    def test_link_that_loads_nothing(self):
        for rel in ('alternate', 'me', 'license', 'author', 'help', 'prev', 'next'):
            with self.subTest(rel):
                self.assert_ok({'index.html': f'<link rel="{rel}" href="https://cdn.test/">'})
        for rel in ('preload', 'preconnect', 'unknown', 'me stylesheet'):
            with self.subTest(rel):
                self.assert_fault({'index.html': f'<link rel="{rel}" href="https://cdn.test/">'},
                                  'index.html: resource from another site: https://cdn.test/')

    def test_redirect(self):
        page = '<meta http-equiv="refresh" content="0; url={}">'.format
        self.assert_ok({'index.html': '', 'old/index.html': page(ROOT)})
        self.assert_fault({'old/index.html': page(f'{ROOT}no/')}, f'old/index.html: broken link: {ROOT}no/')
        self.assert_fault({'old/index.html': page('https://cdn.test/')},
                          'old/index.html: resource from another site: https://cdn.test/')

    def test_all_faults_are_returned(self):
        self.assertEqual(faults({'index.html': '<a href="/no/">x</a><a href="#no">y</a>',
                                 'apps/index.html': '<img src="/i.png">', 'i.png': ''}),
                         ['apps/index.html: image without alt text: /i.png',
                          'index.html: broken link: /no/',
                          'index.html: missing anchor: #no'])

    def test_no_page(self):
        self.assert_fault({'s.css': ''}, 'site: no page found: *.html')


if __name__ == '__main__':
    unittest.main()
