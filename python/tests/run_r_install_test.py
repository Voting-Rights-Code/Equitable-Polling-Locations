'''Tests for the R install failure warning of .devcontainer/run_r_install.sh.

Each test runs the real script with a temporary HOME and a stub ``sudo``, so
no test installs R packages or changes the real ``~/.bashrc``.
'''
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

# Windows has no pty module. A plain import would stop the whole pytest run there.
pty = pytest.importorskip('pty')

pytestmark = pytest.mark.skipif(shutil.which('bash') is None, reason='bash is not on PATH')

TESTS_FOLDER = Path(__file__).resolve().parent
SCRIPT = TESTS_FOLDER.parents[1] / '.devcontainer' / 'run_r_install.sh'

FAILED_STATUS = 7
BANNER_HEADLINE = '# R PACKAGE INSTALL FAILED on '
BASHRC_LINE = (
    'if [[ $- == *i* && -t 2 && -f ~/.r-install-failed ]]; then '
    'printf "%s\\n" "$(< ~/.r-install-failed)" >&2; fi  # added by run_r_install.sh'
)

STUB_SUDO = '''#!/usr/bin/env bash
case "$1" in
    Rscript) exit "$STUB_RSCRIPT_STATUS" ;;
    tee) cat > /dev/null ;;
    *) echo "stub sudo: unexpected command: $*" >&2; exit 99 ;;
esac
'''


@pytest.fixture(name='environment')
def environment_fixture(tmp_path):
    '''Environment variables with a temporary HOME and the stub ``sudo`` first on PATH.'''
    (tmp_path / '.bashrc').touch()
    stub_folder = tmp_path / 'stub_bin'
    stub_folder.mkdir()
    stub_sudo = stub_folder / 'sudo'
    stub_sudo.write_text(STUB_SUDO)
    stub_sudo.chmod(0o755)
    search_path = os.pathsep.join([str(stub_folder), os.environ['PATH']])
    # With the real sudo, the script would change the R library of this machine.
    assert shutil.which('sudo', path=search_path) == str(stub_sudo)
    return {**os.environ, 'HOME': str(tmp_path), 'PATH': search_path}


def run_install(environment, rscript_status):
    '''Run the install script, with ``sudo Rscript`` ending with the given status.

    The script is called by a relative path from another folder, so that a
    retry command built from the current folder or from ``$0`` is wrong.
    '''
    return subprocess.run(
        ['bash', os.path.relpath(SCRIPT, TESTS_FOLDER)],
        cwd=TESTS_FOLDER,
        env={**environment, 'STUB_RSCRIPT_STATUS': str(rscript_status)},
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False,
    )


def start_shell(environment, command, stderr):
    '''Run a command in a new interactive bash and return the finished process.

    The shell gets its own session. Otherwise it takes the terminal that
    pytest runs in, and the job control of that terminal stops pytest.
    '''
    return subprocess.run(
        ['bash', '-ic', command],
        env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr,
        start_new_session=True, text=True, timeout=60, check=False,
    )


def open_terminal(environment, command):
    '''Run a command in a new interactive bash that has a terminal as its stderr.

    Returns:
        The text that the terminal received, and the stdout of the shell.
    '''
    terminal, shell_side = pty.openpty()
    try:
        try:
            shell = start_shell(environment, command, stderr=shell_side)
        finally:
            os.close(shell_side)
        received = b''
        while True:
            try:
                chunk = os.read(terminal, 4096)
            except OSError:  # Linux reports the end of a pseudo-terminal as an error.
                break
            if not chunk:
                break
            received += chunk
    finally:
        os.close(terminal)
    return received.decode().replace('\r\n', '\n'), shell.stdout


def count_bashrc_lines(home):
    '''Count the lines of ``.bashrc`` that are exactly the warning line.'''
    return (home / '.bashrc').read_text().splitlines().count(BASHRC_LINE)


def test_failed_install_writes_banner_and_bashrc_line(environment, tmp_path):
    '''A failed install leaves the full banner in the marker, shows it once, and sets up new terminals.'''
    result = run_install(environment, FAILED_STATUS)

    assert result.returncode == 0
    marker = tmp_path / '.r-install-failed'
    banner = marker.read_text()
    assert re.search(
        rf'^{BANNER_HEADLINE}\d{{4}}-\d\d-\d\dT\d\d:\d\d:\d\d\S+ \(exit {FAILED_STATUS}\)$', banner, re.MULTILINE)
    assert '# Full output: /tmp/r-install.log\n' in banner
    assert f'#     bash {SCRIPT}\n' in banner
    assert f'remove it with: rm {marker}\n' in banner
    assert result.stderr.count(BANNER_HEADLINE) == 1
    assert banner in result.stderr
    assert count_bashrc_lines(tmp_path) == 1


def test_second_failed_install_adds_no_second_bashrc_line(environment, tmp_path):
    '''Two failed installs leave one warning line in ``.bashrc``.'''
    run_install(environment, FAILED_STATUS)
    run_install(environment, FAILED_STATUS)

    assert count_bashrc_lines(tmp_path) == 1


def test_bashrc_without_final_newline_keeps_its_last_line(environment, tmp_path):
    '''The warning line does not join a last line that has no newline.'''
    (tmp_path / '.bashrc').write_text('alias ll="ls -l"')

    run_install(environment, FAILED_STATUS)

    assert 'alias ll="ls -l"' in (tmp_path / '.bashrc').read_text().splitlines()
    assert count_bashrc_lines(tmp_path) == 1


def test_successful_install_removes_marker(environment, tmp_path):
    '''A successful install after a failed one removes the marker.'''
    run_install(environment, FAILED_STATUS)
    assert (tmp_path / '.r-install-failed').exists()

    result = run_install(environment, 0)

    assert result.returncode == 0
    assert not (tmp_path / '.r-install-failed').exists()


def test_new_terminal_shows_banner(environment):
    '''After a failed install, a new terminal shows the banner and then runs its command.'''
    run_install(environment, FAILED_STATUS)

    terminal_text, stdout = open_terminal(environment, 'echo STILL_ALIVE')

    assert terminal_text.count(BANNER_HEADLINE) == 1
    assert 'STILL_ALIVE' in stdout


def test_no_banner_when_stderr_is_not_a_terminal(environment, tmp_path):
    '''An interactive shell whose stderr is a pipe does not show the banner.'''
    run_install(environment, FAILED_STATUS)
    assert count_bashrc_lines(tmp_path) == 1

    shell = start_shell(environment, 'echo STILL_ALIVE', stderr=subprocess.PIPE)

    assert BANNER_HEADLINE not in shell.stderr
    assert 'STILL_ALIVE' in shell.stdout


def test_marker_content_is_shown_and_not_run(environment, tmp_path):
    '''A new terminal shows shell code in the marker as text and does not run it.'''
    run_install(environment, FAILED_STATUS)
    pwned = tmp_path / 'pwned'
    marker_text = f'$(touch {pwned})\n`touch {pwned}`\n'
    (tmp_path / '.r-install-failed').write_text(marker_text)

    terminal_text, _ = open_terminal(environment, 'echo STILL_ALIVE')

    assert marker_text in terminal_text
    assert not pwned.exists()


@pytest.mark.parametrize('command, expected_output', [
    ('echo "status=$?"', 'status=0'),
    ('set -eu; . ~/.bashrc; echo STILL_ALIVE', 'STILL_ALIVE'),
])
def test_bashrc_line_does_nothing_without_marker(environment, tmp_path, command, expected_output):
    '''After a repair, the warning line shows nothing and does not give an error status.'''
    run_install(environment, FAILED_STATUS)
    run_install(environment, 0)
    assert count_bashrc_lines(tmp_path) == 1

    terminal_text, stdout = open_terminal(environment, command)

    assert BANNER_HEADLINE not in terminal_text
    assert expected_output in stdout
