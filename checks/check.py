#!/usr/bin/env python3
"""Build the site and check it: links, images, outside resources, accessibility."""
import json, os, re, subprocess, sys, tempfile, threading, tomllib
from functools import partial
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

REPO = Path(__file__).resolve().parent.parent
PREVIEW_URL = 'https://exemple.test/a/b/'
ADDRESSES = ('href', 'xlink:href', 'src', 'srcset', 'imagesrcset', 'poster', 'data', 'action', 'formaction')
CSS_ADDRESS = re.compile(r'''url\(\s*(?:"([^"]*)"|'([^']*)'|([^)"'\s]*))\s*\)|@import\s*(?:"([^"]*)"|'([^']*)')''', re.I)
# A <link> with only these values loads nothing.
LINK_ONLY = {'canonical', 'alternate', 'me', 'license', 'author', 'help', 'prev', 'next'}


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags, self.ids = [], set()
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = {name: value or '' for name, value in attrs}
        self.tags.append((tag, attrs))
        if 'id' in attrs:
            self.ids.add(attrs['id'])


def redirect_target(tag, attrs):
    """Return where a <meta http-equiv="refresh"> sends the reader, or None."""
    if tag == 'meta' and attrs.get('http-equiv', '').lower() == 'refresh':
        found = re.match(r'\s*[\d.]*\s*[;,]\s*(?:url\s*=)?(.*)', attrs.get('content', ''), re.I | re.S)
        return found and found[1].strip(' \'"') or None


def check(folder, base_url):
    """Return the faults of the site built in `folder` to be served at `base_url`."""
    folder = Path(folder)
    base = urlsplit(base_url)
    pages = {f.relative_to(folder).as_posix(): Page(f.read_text(encoding='utf-8'))
             for f in sorted(folder.rglob('*.html'))}
    if not pages:
        return ['site: no page found: *.html']
    faults = []

    def resolve(source, address, value, may_leave):
        url = urlsplit(urljoin(address, value.strip()))
        # http:// and https:// on our host are both the site.
        if url.scheme not in ('http', 'https') or url.netloc.lower() != base.netloc.lower():
            if not may_leave:
                faults.append(f'{source}: resource from another site: {value}')
            return
        if value.startswith('#') or not value:
            name = source
        else:
            # "https://host" without a final slash is the home page.
            path = url.path or '/'
            if not path.startswith(base.path):
                faults.append(f'{source}: link leaves the site folder {base.path}: {value}')
                return
            name = unquote(path[len(base.path):])
            if not name or name.endswith('/'):
                name += 'index.html'
            if (folder / name).is_dir():
                faults.append(f'{source}: final / is missing: {value}')
                return
            if not (folder / name).is_file():
                faults.append(f'{source}: broken link: {value}')
                return
        if url.fragment and name in pages and unquote(url.fragment) not in pages[name].ids:
            faults.append(f'{source}: missing anchor: {value}')

    for name, page in pages.items():
        # The server sends the 404 page for any address, so relative links in it must not work.
        path = 'no/such/page' if name == '404.html' else quote(name.removesuffix('index.html'))
        address = urljoin(base_url, path)
        for tag, attrs in page.tags:
            if tag == 'style':
                faults.append(f'{name}: style element is not allowed: <style>')
            if 'style' in attrs:
                faults.append(f'{name}: style attribute is not allowed: <{tag} style="{attrs["style"]}">')
            if tag == 'base':
                faults.append(f'{name}: base element is not allowed: {attrs.get("href", "<base>")}')
                continue
            if tag == 'img' and 'alt' not in attrs:
                faults.append(f'{name}: image without alt text: {attrs.get("src", "<img>")}')
            if tag == 'svg' and attrs.get('role') == 'img' and not (attrs.get('aria-label') or attrs.get('aria-labelledby')):
                faults.append(f'{name}: svg image without a name: <svg viewbox="{attrs.get("viewbox", "")}">')
            target = redirect_target(tag, attrs)
            if target:
                resolve(name, address, target, False)
            rel = set(attrs.get('rel', '').lower().split())
            may_leave = tag in ('a', 'area') or (tag == 'link' and rel and rel <= LINK_ONLY)
            for key in ADDRESSES:
                if key not in attrs:
                    continue
                values = [attrs[key]]
                if key in ('srcset', 'imagesrcset'):
                    values = [part.split()[0] for part in attrs[key].split(',') if part.strip()] or ['']
                for value in values:
                    if not value.strip() and tag not in ('a', 'area', 'form'):
                        faults.append(f'{name}: empty address: <{tag}>')
                    else:
                        resolve(name, address, value, may_leave)

    for f in sorted(folder.rglob('*.css')):
        name = f.relative_to(folder).as_posix()
        css = re.sub(r'/\*.*?\*/', '', f.read_text(encoding='utf-8'), flags=re.S)
        for match in CSS_ADDRESS.finditer(css):
            value = next((group for group in match.groups() if group is not None))
            if not value.startswith('#'):
                resolve(name, urljoin(base_url, quote(name)), value, False)
    return faults


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def accessibility(root, site, temp):
    """Run pa11y-ci on every page of `site`, in light then in dark mode."""
    pa11y = REPO / 'checks/node_modules/.bin/pa11y-ci'
    if not pa11y.is_file():
        return ['accessibility: pa11y-ci is not installed (see README.md): checks/node_modules']
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietHandler, directory=root))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    start = f'http://127.0.0.1:{server.server_port}{urlsplit(PREVIEW_URL).path}'
    urls = []
    for f in sorted(site.rglob('*.html')):
        name = f.relative_to(site).as_posix()
        # pa11y would follow a redirect out to the real site, which is blocked.
        if any(redirect_target(*tag) for tag in Page(f.read_text(encoding='utf-8')).tags):
            print(f'Redirect page, not tested for accessibility: {name}')
        else:
            urls.append(start + quote(name))
    faults = []
    # This Chrome flag is internal: if an update drops it, "dark" silently tests light again.
    for mode, extra in (('light', []), ('dark', ['--blink-settings=preferredColorScheme=0'])):
        # No outside request: a site that is down must not fail the check.
        args = ['--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1', *extra]
        config = temp / f'pa11y-{mode}.json'
        config.write_text(json.dumps({
            'defaults': {'standard': 'WCAG2AA', 'chromeLaunchConfig': {'headless': 'shell', 'args': args}},
            'urls': urls,
        }))
        print(f'\nAccessibility, {mode} mode', flush=True)
        if subprocess.run([pa11y, '--config', config]).returncode:
            faults.append(f'accessibility ({mode}): pa11y-ci failed: see its report above')
    server.shutdown()
    return faults


def main():
    pinned = re.search(r'^HUGO_VERSION=(\S+)', (REPO / 'hugo.version').read_text(), re.M)[1]
    hugo = os.environ.get('HUGO') or os.path.expanduser('~/.local/bin/hugo')
    try:
        found = subprocess.run([hugo, 'version'], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        sys.exit(f'Hugo {pinned} is needed (see README.md), it does not run: {hugo}')
    if not re.search(rf'\bv{re.escape(pinned)}\b', found):
        sys.exit(f'Hugo {pinned} is needed (see hugo.version), found: {found.strip()}')
    production_url = tomllib.loads((REPO / 'hugo.toml').read_text(encoding='utf-8'))['baseURL']

    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        root = temp / 'preview'
        builds = [(production_url, temp / 'production'),
                  (PREVIEW_URL, root / urlsplit(PREVIEW_URL).path.strip('/'))]
        faults = []
        for url, folder in builds:
            print(f'Build for {url}', flush=True)
            if subprocess.run([hugo, '--panicOnWarning', '--noBuildLock', '--baseURL', url,
                               '--destination', folder], cwd=REPO).returncode:
                sys.exit('The build failed, nothing was checked.')
            faults += [f'{fault}  [{url}]' for fault in check(folder, url)]
        faults += accessibility(root, builds[1][1], temp)

    print('\n' + ('\n'.join(faults) + f'\n{len(faults)} fault(s).' if faults else 'No fault.'))
    sys.exit(bool(faults))


if __name__ == '__main__':
    main()
