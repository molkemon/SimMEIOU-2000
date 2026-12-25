import io, zipfile

import pytest

from launcher import git
from launcher.tests.fakes import FakeHost

HKCU, HKLM = 'HKEY_CURRENT_USER', 'HKEY_LOCAL_MACHINE'
NEW = (0, 'git version 2.51.0.windows.1\n')


def linux(release, *programs, **kw):
    return FakeHost(windows=False, files={'/etc/os-release': release}, programs={p: (0, '') for p in programs}, **kw)


def test_version_and_too_old():
    h = FakeHost(windows=False, programs={'/usr/bin/git': (0, 'git version 2.39.5 (Apple Git-154)')})
    assert git.find(h).version == (2, 39, 5)
    h.program('/usr/bin/git', (0, 'git version 2.17.1'))
    assert git.find(h).version < git.MINIMUM
    h.program('/usr/local/bin/git', (0, 'git version 2.44.0'))         # a newer one elsewhere is taken instead
    assert git.find(h).path == '/usr/local/bin/git'


def test_broken_git_is_not_git():
    h = FakeHost(programs={r'C:\Windows\System32\git.exe': (1, 'xcrun: error')})
    assert git.find(h) is None


@pytest.mark.parametrize('place', [r'C:\Program Files\Git\cmd\git.exe', r'C:\Users\Jürgen Müller\AppData\Local\Programs\Git\cmd\git.exe'])
def test_stale_path_after_an_installation(place):
    h = FakeHost()
    assert git.find(h) is None
    h.program(place, NEW)
    assert git.find(h).path == place


def test_custom_folder_from_the_registry():
    h = FakeHost(registry={(HKLM, r'SOFTWARE\GitForWindows', 'InstallPath'): r'D:\Tools\Git'})
    h.program(r'D:\Tools\Git\cmd\git.exe', NEW)
    assert git.find(h).path == r'D:\Tools\Git\cmd\git.exe'
    h = FakeHost(registry={(HKCU, 'Environment', 'Path'): r'C:\x;D:\scoop\shims;relative'})
    h.program(r'D:\scoop\shims\git.exe', NEW)
    assert git.find(h).path == r'D:\scoop\shims\git.exe'


def test_our_own_copy():
    h = FakeHost()
    h.program(git.mingit_exe(h, r'C:\data'), NEW)
    assert git.find(h, r'C:\data').path.startswith(r'C:\data\git\mingit-')


def test_windows_plans():
    h = FakeHost()
    assert [p.kind for p in git.plans(h)] == ['mingit']
    h.program(h.env['LOCALAPPDATA'] + r'\Microsoft\WindowsApps\winget.exe')
    plan = git.plans(h)[0]
    assert plan.command[1:] == ['install', '--id', 'Git.Git', '-e', '--source', 'winget']
    assert [p.kind for p in git.plans(h)] == ['winget', 'mingit']


@pytest.mark.parametrize('release, manager, command', [
    ('ID=ubuntu\nID_LIKE=debian\n', 'apt-get', 'install -y git'),
    ('ID=linuxmint\nID_LIKE="ubuntu debian"\n', 'apt-get', 'install -y git'),
    ('ID=fedora\nVARIANT_ID=workstation\n', 'dnf', 'install -y git'),
    ('ID="rocky"\nID_LIKE="rhel centos fedora"\n', 'dnf', 'install -y git'),
    ('ID=endeavouros\nID_LIKE=arch\n', 'pacman', '-S --needed --noconfirm git'),
    ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', 'zypper', '--non-interactive install git')])
def test_linux_plans(release, manager, command):
    h = linux(release, '/usr/bin/pkexec', *(f'/usr/bin/{m}' for m in git.MANAGERS))
    p = git.plans(h)[0]
    assert p.kind == 'package' and p.command == ['/usr/bin/pkexec', f'/usr/bin/{manager}', *command.split()]
    assert p.shown == f'pkexec {manager} {command}'


@pytest.mark.parametrize('release, extra', [
    ('ID=fedora\nVARIANT_ID=silverblue\n', ()), ('ID=steamos\nID_LIKE=arch\n', ()), ('ID=nixos\n', ()), ('ID=void\n', ()), ('', ()),
    ('ID=fedora\n', ('/run/ostree-booted',)), ('ID="opensuse"\nID_LIKE=suse\n', ('/usr/sbin/transactional-update',))])
def test_immutable_and_unknown_systems_only_get_instructions(release, extra):
    h = linux(release, '/usr/bin/pkexec', '/usr/bin/dnf', '/usr/bin/pacman', '/usr/bin/zypper', *extra)
    p = git.plans(h)[0]
    assert p.kind == 'manual' and not p.command and p.why


def test_without_pkexec_the_command_is_only_shown():
    p = git.plans(linux('ID=debian\n', '/usr/bin/apt-get'))[0]
    assert (p.kind, p.command, p.shown) == ('manual', [], 'sudo apt-get install -y git')


def test_package_manager_only_from_system_folders():
    h = linux('ID=debian\n', '/home/jürgen/bin/apt-get', '/home/jürgen/bin/pkexec', env={'PATH': '/home/jürgen/bin:/usr/bin'})
    assert git.plans(h)[0].kind == 'manual'


def test_outcomes():
    winget, package = git.Plan('winget'), git.Plan('package')
    assert git.outcome(winget, 0) == 'ok'
    assert git.outcome(winget, 0x8A15010C) == git.outcome(winget, 0x8A15010C - (1 << 32)) == git.outcome(winget, 1223) == 'cancelled'
    assert '0x8a15010f' in git.outcome(winget, 0x8A15010F)
    assert git.outcome(package, 126) == git.outcome(package, 127) == 'cancelled'
    assert git.outcome(package, 100, 'E: Could not get lock\n\n') == 'E: Could not get lock'


def archive(tmp_path, *names):
    p = tmp_path / 'x.zip'
    with zipfile.ZipFile(p, 'w') as z:
        for n in names:
            z.writestr(n, 'x')
    return p


def test_unpack(tmp_path):
    out = git.unpack_mingit(archive(tmp_path, 'cmd/git.exe', 'etc/gitconfig'), str(tmp_path / 'dätä'))
    assert (tmp_path / 'dätä' / 'git').iterdir().__next__().name == f"mingit-{git.MINGIT['version']}" and out.endswith(git.MINGIT['version'])
    for bad in ('../evil', '/abs', 'c:/x', 'a\\..\\..\\b'):
        with pytest.raises(ValueError):
            git.unpack_mingit(archive(tmp_path, 'cmd/git.exe', bad), str(tmp_path / 'd2'))
    with pytest.raises(ValueError):
        git.unpack_mingit(archive(tmp_path, 'other.txt'), str(tmp_path / 'd3'))
