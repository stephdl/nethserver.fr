#!/usr/bin/env python3
"""Check the links of the built site that lead to other sites."""
import errno, socket, ssl, sys, time, tomllib
from contextlib import contextmanager
from http.client import HTTPException, InvalidURL
from pathlib import Path
from string import punctuation
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urldefrag, urljoin, urlsplit
from urllib.request import Request, urlopen

from check import REPO, Page

# No "Mozilla/5.0": some sites drop a robot that claims to be a browser.
AGENT = 'weekly-link-check/1.0'
UNKNOWN_HOST = {socket.EAI_NONAME, getattr(socket, 'EAI_NODATA', socket.EAI_NONAME)}
UNREACHABLE = {errno.ECONNREFUSED, errno.ENETUNREACH, errno.EHOSTUNREACH}


def find_links(folder, base_url):
    """Return {link: [pages]} for the links of `folder` that leave the host of `base_url`."""
    folder = Path(folder)
    own = urlsplit(base_url).hostname
    links = {}
    for f in sorted(folder.rglob('*.html')):
        name = f.relative_to(folder).as_posix()
        for tag, attrs in Page(f.read_text(encoding='utf-8')).tags:
            if tag not in ('a', 'area'):
                continue
            for key in ('href', 'xlink:href'):
                if key not in attrs:
                    continue
                link = attrs[key].strip()
                try:
                    full = urldefrag(urljoin(base_url, link)).url
                    url = urlsplit(full)
                    if url.scheme not in ('http', 'https') or url.hostname == own:
                        continue
                    link = full
                except ValueError:
                    pass  # Kept as written, so that it is reported as invalid.
                pages = links.setdefault(link, [])
                if name not in pages:
                    pages.append(name)
    return links


@contextmanager
def ipv4_only():
    # Only the last error of a connection is raised: with no IPv6, "unreachable" would hide an IPv4 timeout.
    lookup = socket.getaddrinfo
    socket.getaddrinfo = lambda host, port, family=0, *rest: lookup(host, port, socket.AF_INET, *rest)
    try:
        yield
    finally:
        socket.getaddrinfo = lookup


def ask(link, timeout):
    """Request `link` once. Return its class, the reason and whether to ask again."""
    try:
        url = urlsplit(link)
        url.port  # Raises on a port over 65535, which would wrap to another one.
        # urllib only takes ASCII.
        address = quote(url._replace(netloc=url.netloc.encode('idna').decode()).geturl(), safe=punctuation)
        request = Request(address, headers={'User-Agent': AGENT})
        with ipv4_only(), urlopen(request, timeout=timeout) as answer:
            return 'good', str(answer.status), False
    except HTTPError as error:
        error.close()
        if error.code in (404, 410):
            return 'dead', str(error.code), True
        if 300 <= error.code < 400:
            return 'tolerated', f'redirect not followed ({error.code})', True
        return 'tolerated', str(error.code), not 400 <= error.code < 500
    except (ValueError, InvalidURL):
        return 'dead', 'invalid address', True
    except (OSError, HTTPException) as error:
        cause = error.reason if isinstance(error, URLError) else error
        if isinstance(cause, str):
            return 'dead', 'invalid address', True
        if isinstance(cause, ssl.SSLCertVerificationError):
            return 'dead', 'bad certificate', True
        if isinstance(cause, ssl.SSLError):
            return 'tolerated', 'TLS error', True
        if isinstance(cause, socket.gaierror):
            if cause.errno in UNKNOWN_HOST:
                return 'dead', 'unknown host', True
            return 'tolerated', 'temporary DNS error', True
        if isinstance(cause, TimeoutError):
            return 'tolerated', 'timeout', True
        if isinstance(cause, OSError) and cause.errno in UNREACHABLE:
            return 'dead', 'refused or unreachable', True
        return 'tolerated', 'connection closed', True


def ask_all(links, delays=(10, 30), pause=1, timeout=20):
    """Return {link: (class, reason)}. `delays` are the waits before each new round."""
    results, todo = {}, list(links)
    for delay in (0, *delays):
        if not todo:
            break
        time.sleep(delay)
        again = []
        for link in todo:
            state, reason, retry = ask(link, timeout)
            results[link] = state, reason
            if retry:
                again.append(link)
            time.sleep(pause)
        todo = again
    return results


def code(text):
    """Show `text` as Markdown code that nothing in it can close."""
    return '`' + ''.join(c if c.isprintable() and c != '`' else quote(c) for c in text) + '`'


def report(links, results):
    """Return the report in Markdown and whether the run must fail."""
    lines = []
    for state in ('dead', 'tolerated', 'good'):
        found = [link for link in links if results[link][0] == state]
        lines += [f'## {state.title()} ({len(found)})', '']
        lines += [f'- {results[link][1]}: {code(link)} on {", ".join(map(code, links[link]))}' for link in found]
        lines += [''] if found else []
    states = [state for state, _ in results.values()]
    # Without these two rules, a runner with no network would be green.
    if not links:
        lines.append('No link found.')
    elif 'good' not in states:
        lines.append('No good link: the network may be down.')
    return '\n'.join(lines).rstrip(), 'good' not in states or 'dead' in states


def main():
    if len(sys.argv) != 2:
        sys.exit('usage: links.py <built folder>')
    base_url = tomllib.loads((REPO / 'hugo.toml').read_text(encoding='utf-8'))['baseURL']
    links = find_links(sys.argv[1], base_url)
    text, red = report(links, ask_all(links))
    print(text)
    sys.exit(red)


if __name__ == '__main__':
    main()
