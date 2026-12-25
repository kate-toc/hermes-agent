"""Offline contract for the publisher's registry step (Linux, PyYAML, jq)."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).parents[1] / 'workflows/downstream-ghcr.yml'
DOCKER = r'''#!/usr/bin/env bash
set -eu
case "$1 $2" in
  'buildx imagetools')
    if [[ $3 == create ]]; then
      [[ "$*" == "buildx imagetools create --prefer-index=false -t $IMAGE:latest $IMAGE@$ROOT" ]]
      echo move >> events
      [[ $FAULT == readback ]] || echo "$ROOT" > latest
      exit 0
    fi
    [[ $3 == inspect ]]
    alias=${4#"$IMAGE:"}
    digest=$ROOT
    if [[ $alias == latest ]]; then
      if [[ $FAULT == denied ]]; then echo 'ERROR: denied' >&2; exit 1; fi
      if [[ ! -f latest ]]; then echo "ERROR: $4: not found" >&2; exit 1; fi
      digest=$(<latest)
    elif [[ $alias == "$CURRENT" && $alias != "$TAG" ]]; then
      digest=$OLD
    elif [[ $alias == "sha-$SHA" && $FAULT == mismatch ]]; then
      digest=$OLD
    elif [[ $alias == "${TAG#v}" && ! -f repaired ]]; then
      if [[ $FAULT == transport ]]; then echo 'ERROR: proxy: not found' >&2; exit 1; fi
      echo "ERROR: $4: not found" >&2; exit 1
    fi
    if [[ $5 == --raw ]]; then
      printf '%s' "$MANIFEST"
      if [[ $FAULT == split-root ]]; then printf ' '; fi
    else echo "$digest"; fi
    if [[ $FAULT == version-error && $alias == "$CURRENT" ]] ||
       [[ $FAULT == latest-error && $alias == latest && -f latest ]]; then exit 1; fi ;;
  'tag '*) [[ $3 == "$IMAGE:${TAG#v}" ]] ;;
  'push '*) [[ $2 == "$IMAGE:${TAG#v}" ]]; echo repair >> events; : > repaired ;;
  '--config '*) [[ $3 == pull && $4 == "$IMAGE@$ROOT" ]]; echo pull >> events; [[ $FAULT != pull ]] ;;
  'pull '*) [[ $2 == "$IMAGE@$OLD" ]] ;;
  'image inspect')
    if [[ $3 == "$IMAGE@$ROOT" ]]; then
      [[ $4 == --format && $5 == '{{.Id}}' ]]
      if [[ $FAULT == wrong-image ]]; then echo "$OLD"; else echo "$ID"; fi
      exit 0
    fi
    [[ $3 == "$IMAGE@$OLD" ]]
    printf '[{"Config":{"Labels":{"org.opencontainers.image.version":"%s","org.opencontainers.image.source":"https://github.com/kate-toc/hermes-agent"}}}]' "$CURRENT" ;;
  *) exit 2 ;;
esac
'''


def link_tools(directory: Path, *tools: str) -> None:
    for tool in ('bash', 'jq', 'grep', *tools):
        executable = shutil.which(tool)
        if executable is None:
            raise FileNotFoundError(tool)
        (directory / tool).symlink_to(executable)


class Publication(unittest.TestCase):
    def publish(self, current='', fault='', success=True, classic=False, promoted=True):
        job = yaml.safe_load(WORKFLOW.read_text())['jobs']['publish']
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            link_tools(d, 'sort', 'mktemp', 'cat', 'sha256sum')
            (d / 'docker').write_text(DOCKER)
            (d / 'docker').chmod(0o700)
            config, old = ('sha256:' + c * 64 for c in 'ab')
            manifest = '{"config":{"digest":"' + config + '"}}'
            root = 'sha256:' + hashlib.sha256(manifest.encode()).hexdigest()
            image_id = config if classic else root
            (d / 'release-image').mkdir()
            (d / 'release-image/image-id.txt').write_text(image_id)
            output = d / 'output'
            output.touch()
            if current:
                (d / 'latest').write_text(root if current == 'same' else old)
            env = dict(PATH=tmp, TMPDIR=tmp, ROOT=root, OLD=old, CURRENT=current, FAULT=fault,
                       GITHUB_OUTPUT=str(output), MANIFEST=manifest, ID=image_id,
                       IMAGE=job['env']['IMAGE'], TAG='v1.10.0-k.10', SHA='c' * 40,
                       GITHUB_REPOSITORY='kate-toc/hermes-agent', BUILD_RUN='1',
                       GITHUB_STEP_SUMMARY=str(d / 'summary'))
            result = subprocess.run(['/bin/bash', '-ec', job['steps'][-1]['run']], cwd=d,
                                    env=env, capture_output=True, text=True, check=False, timeout=10)
            self.assertEqual(result.returncode == 0, success, result.stderr)
            self.assertEqual(output.read_text(), f'digest={root}\n' if success and promoted else '')
            return (d / 'events').read_text().splitlines() if (d / 'events').exists() else []

    def test_publish_after_repair_and_pull(self):
        for current in ('', 'v1.9.99-k.99', 'v1.10.0-k.9'):
            with self.subTest(current=current):
                self.assertEqual(self.publish(current), ['repair', 'pull', 'move'])

    def test_recovery_does_not_rewind_or_repush(self):
        for current in ('same', 'v1.10.0-k.11', 'v1.11.0-k.1', 'v2.0.0-k.1'):
            with self.subTest(current=current):
                self.assertEqual(self.publish(current, promoted=current == 'same'), ['repair', 'pull'])

    def test_receipt_requires_verified_root_and_image(self):
        self.assertEqual(self.publish(fault='split-root', classic=True, success=False), [])
        self.assertEqual(self.publish(fault='wrong-image', classic=True, success=False), ['repair', 'pull'])
        self.assertEqual(self.publish(classic=True), ['repair', 'pull', 'move'])

    def test_public_receipt(self):
        workflow = yaml.safe_load(WORKFLOW.read_text())
        self.assertEqual(workflow.get('run-name'),
                         'Publish downstream build ${{ github.event.workflow_run.id || inputs.build_run }}')
        jobs = workflow['jobs']
        for job in jobs.values():
            for step in job['steps']:
                if 'run' in step:
                    subprocess.run(['/bin/bash', '-n'], input=step['run'], text=True, check=True, timeout=10)
        receipt = jobs['receipt']
        self.assertEqual(receipt['permissions'], {})
        self.assertEqual(receipt['needs'], ['admission', 'publish'])
        self.assertEqual(receipt['if'], "success() && needs.publish.outputs.digest != ''")
        self.assertEqual(receipt['name'], 'receipt ${{ needs.admission.outputs.build }} '
                         '${{ needs.admission.outputs.tag }} ${{ needs.admission.outputs.sha }} '
                         '${{ needs.publish.outputs.digest }}')
        for job, fields in [('admission', ('build', 'tag', 'sha')), ('publish', ('digest',))]:
            step = jobs[job]['steps'][-1]
            for field in fields:
                binding = '${{ steps.' + step['id'] + '.outputs.' + field + ' }}'
                self.assertEqual(jobs[job]['outputs'][field], binding)

    def test_admitted_build_outputs(self):
        jobs = yaml.safe_load(WORKFLOW.read_text())['jobs']
        repo = {'full_name': 'kate-toc/hermes-agent'}
        tag, sha = 'v1.10.0-k.10', 'c' * 40
        run = dict(id=123, repository=repo, head_repository=repo, event='push', status='completed',
                   conclusion='success', path='.github/workflows/downstream.yml', head_branch=tag, head_sha=sha)
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            link_tools(d)
            (d / 'run.json').write_text(json.dumps(run))
            (d / 'git').write_text('''#!/usr/bin/env bash
case ${3:-} in
  cat-file) echo tag ;;
  rev-parse|rev-list) echo "$COMMIT" ;;
  *) [[ $1 == init || $3 == fetch ]] ;;
esac
''')
            (d / 'git').chmod(0o700)
            output = d / 'output'
            env = dict(PATH=tmp, COMMIT=sha, DEFAULT_BRANCH='kate/develop', BUILD_RUN='123',
                       GITHUB_REPOSITORY=repo['full_name'], GITHUB_OUTPUT=str(output))
            subprocess.run(['/bin/bash', '-ec', jobs['admission']['steps'][-1]['run']], cwd=d,
                           env=env, check=True, capture_output=True, timeout=10)
            self.assertEqual(output.read_text(), f'build=123\ntag={tag}\nsha={sha}\n')

    def test_failed_inspect_even_with_correct_stdout(self):
        for fault, extra in [('version-error', []), ('latest-error', ['move'])]:
            with self.subTest(fault=fault):
                current = 'v1.9.0-k.1' if not extra else ''
                self.assertEqual(self.publish(current, fault, success=False), ['repair', 'pull'] + extra)

    def test_refuse_uncertain_state(self):
        for current in ('v1.9.0-k.01', 'v1.10.0-k.10', 'unknown'):
            with self.subTest(current=current):
                self.assertEqual(self.publish(current, success=False), ['repair', 'pull'])
        self.assertEqual(self.publish(fault='mismatch', success=False), [])
        self.assertEqual(self.publish(fault='transport', success=False), [])
        self.assertEqual(self.publish(fault='pull', success=False), ['repair', 'pull'])
        self.assertEqual(self.publish(fault='denied', success=False), ['repair', 'pull'])
        self.assertEqual(self.publish(fault='readback', success=False), ['repair', 'pull', 'move'])


if __name__ == '__main__':
    unittest.main()
