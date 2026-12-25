"""Release images are selected by template and version, never by browser-supplied URLs."""
import json
import re
import subprocess as sp


def reference(version, template):
    if template not in ('base', 'developer', 'ai', 'full') or not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('Invalid release image')
    return f'ghcr.io/whtkim/ai-cage:{version}-{template}'


def prepare(version, template, source, progress):
    ref = reference(version, template)
    progress('pull')
    sp.run(['docker', 'pull', ref], check=True, timeout=1800)
    progress('verify')
    image = json.loads(sp.check_output(['docker', 'image', 'inspect', ref], text=True, timeout=30))[0]
    labels = image['Config'].get('Labels') or {}
    if (labels.get('io.aicage.software') != template or labels.get('io.aicage.distribution') != 'public'
            or labels.get('org.opencontainers.image.version') != version or image['Os'] != 'linux'):
        raise ValueError('Unexpected GHCR image metadata')
    digest = image['Id']
    if source in ('native','ghcr'):
        parent = next(item for item in image['RepoDigests'] if item.startswith('ghcr.io/whtkim/ai-cage@sha256:'))
        stage = 'native' if source == 'native' else 'graphics'
        target = 'aicage-' + stage + ':' + version + '-' + template
        progress('build')
        sp.run(['docker', 'build', '-f', 'desktop/Native.Dockerfile', '--target', stage,
                '--build-arg', 'DESKTOP_IMAGE='+parent,
                '--build-arg', 'SOFTWARE='+template, '-t', target, 'desktop'], check=True, timeout=3600)
        digest = sp.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', target],
                                 text=True, timeout=30).strip()
    progress('verify')
    sp.run(['docker','run','--rm','--network','none','--read-only','--entrypoint','test',
            digest,'-s','/usr/local/share/aicage/packages.tsv'], check=True, timeout=45)
    return digest
