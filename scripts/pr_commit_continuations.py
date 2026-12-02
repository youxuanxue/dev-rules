#!/usr/bin/env python3
"""Prepare or verify the full commit list for an oversized GitHub PR."""
import argparse
import json
import runpy
import subprocess
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='main')
    sub = parser.add_subparsers(dest='command', required=True)
    prepare = sub.add_parser('prepare')
    prepare.add_argument('intro', type=Path)
    prepare.add_argument('out', type=Path, help='new output directory')
    verify = sub.add_parser('verify')
    verify.add_argument('pr', help='PR number or URL in current repository')
    args = parser.parse_args()
    guard = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'global/hooks/gh-pr-guard.py'))
    cwd = str(Path.cwd())
    entries = guard['_commit_entries_for_body'](cwd, args.base)
    index, comments = guard['_overflow_manifest'](entries)
    if not index:
        parser.exit(1, 'Commit list fits in a normal PR body.\n')
    head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    short = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], text=True).strip()
    if args.command == 'prepare':
        body = f'{args.intro.read_text().rstrip()}\n\n## 提交\n{index}\n\n最新提交：{short}\n'
        body += '\n🤖 Generated with [Claude Code](https://claude.com/claude-code)\n'
        errors = guard['validate_body_text'](body, commit_entries=entries, head_short=short)
        if errors:
            parser.exit(1, '\n'.join(errors) + '\n')
        args.out.mkdir(exist_ok=False)
        (args.out / 'body.md').write_text(body)
        for n, text in enumerate(comments, 1):
            (args.out / f'part-{n:04d}.md').write_text(text)
    else:
        pr = json.loads(subprocess.check_output(['gh', 'pr', 'view', args.pr, '--json',
                        'baseRefName,headRefOid,body,comments'], text=True))
        errors = guard['validate_body_text'](pr['body'], commit_entries=entries, head_short=short)
        actual = [c['body'] for c in pr['comments'] if c['body'].startswith(index.split(' -->', 1)[0] + ':')]
        if pr['headRefOid'] != head or pr['baseRefName'] != args.base or errors or actual != comments:
            parser.exit(1, 'PR head, base, commit index, or continuation comments do not match Git.\n')
        print(f'Verified {len(entries)} commits across {len(comments)} comments for {short}.')


if __name__ == '__main__':
    main()
