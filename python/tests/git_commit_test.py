''' Tests for python.utils.git_commit, against real git repositories in temporary folders. '''

import subprocess

import pytest

from python.utils import git_commit
from python.utils.git_commit import RunRecordError, get_run_commit_hash, get_run_username

PYTHON_FOLDER_PATHS = [
    'python/solver/model_run.py',
    'python/scripts/bash_setup.sh',
    'python/tests/test_results.csv',
    'python/solver/new_kind_of_code.xyz',
]
''' Examples from python/. The file type must not matter, so one type is made up. '''

OTHER_PATHS = [
    'run.py',
    'environment.yml',
    'R/result_analysis/Basic_analysis.r',
    'datasets/configs/template_configs/config_template_example.yaml_template',
    'docs/python/notes.md',
]
''' Examples from outside python/ at the top of the project. The run does not read them. '''


def _git(repo_root, *git_args: str) -> str:
    ''' Run git in repo_root and return its output. '''
    result = subprocess.run(
        ['git', '-C', str(repo_root), *git_args], capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def _commit(repo_root):
    ''' Commit what is staged. '''
    _git(
        repo_root, '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
        'commit', '--quiet', '-m', 'a commit',
    )


@pytest.fixture(name='repo_root')
def fixture_repo_root(tmp_path, monkeypatch):
    ''' A git repository with one commit of every file in PYTHON_FOLDER_PATHS and OTHER_PATHS, and a .gitignore. '''
    # Keep the developer's own git settings, such as their name and commit signing, out of the tests.
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    for path in PYTHON_FOLDER_PATHS + OTHER_PATHS:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text('first version\n', encoding='utf-8')
    (tmp_path / '.gitignore').write_text('ignored_folder/\n', encoding='utf-8')
    _git(tmp_path, 'init', '--quiet')
    _git(tmp_path, 'add', '.')
    _commit(tmp_path)
    return tmp_path


def _change(repo_root, path: str):
    ''' Change a tracked file and do not stage it. '''
    (repo_root / path).write_text('second version\n', encoding='utf-8')


def _stage_change(repo_root, path: str):
    ''' Change a tracked file and stage it. '''
    _change(repo_root, path)
    _git(repo_root, 'add', path)


def _delete(repo_root, path: str):
    ''' Delete a tracked file and do not stage it. '''
    (repo_root / path).unlink()


def _make_new(repo_root, path: str):
    ''' Make git see the file as new: it is on disk, and it is not in the last commit. '''
    _git(repo_root, 'rm', '--quiet', '--cached', path)
    _commit(repo_root)


EVERY_KIND_OF_CHANGE = pytest.mark.parametrize('make_change', [_change, _stage_change, _delete, _make_new])


def test_clean_checkout_returns_the_head_commit(repo_root):
    ''' With no uncommitted change, the result is the full hash of HEAD and nothing else. '''
    assert get_run_commit_hash(repo_root=str(repo_root)) == _git(repo_root, 'rev-parse', 'HEAD')


@EVERY_KIND_OF_CHANGE
@pytest.mark.parametrize('path', PYTHON_FOLDER_PATHS)
def test_uncommitted_file_in_python_stops(repo_root, make_change, path):
    ''' Any kind of change to any file in python/ raises an error that names the file, the remedy and the flag. '''
    make_change(repo_root, path)

    with pytest.raises(RunRecordError) as error_info:
        get_run_commit_hash(repo_root=str(repo_root))

    assert path in str(error_info.value)
    assert 'Commit and push them' in str(error_info.value)
    assert '--allow-uncommitted' in str(error_info.value)


@EVERY_KIND_OF_CHANGE
@pytest.mark.parametrize('path', OTHER_PATHS)
def test_uncommitted_file_outside_python_does_not_stop(repo_root, make_change, path):
    ''' Any kind of change to a file outside python/ gives the hash of HEAD, with no mark. '''
    make_change(repo_root, path)

    assert get_run_commit_hash(repo_root=str(repo_root)) == _git(repo_root, 'rev-parse', 'HEAD')


def test_new_script_in_a_new_folder_stops(repo_root):
    ''' Git can report a new folder without its files. The error must still name the script. '''
    (repo_root / 'python' / 'one_off').mkdir()
    (repo_root / 'python' / 'one_off' / 'fix_data.py').write_text('FIX = 1\n', encoding='utf-8')

    with pytest.raises(RunRecordError, match='python/one_off/fix_data.py'):
        get_run_commit_hash(repo_root=str(repo_root))


def test_script_that_git_ignores_does_not_stop(repo_root):
    ''' A script that .gitignore covers does not count, even though it is in python/. '''
    (repo_root / 'python' / 'ignored_folder').mkdir()
    (repo_root / 'python' / 'ignored_folder' / 'scratch.py').write_text('SCRATCH = 1\n', encoding='utf-8')

    assert get_run_commit_hash(repo_root=str(repo_root)) == _git(repo_root, 'rev-parse', 'HEAD')


def test_allow_uncommitted_marks_the_hash(repo_root):
    ''' With the override, an uncommitted change gives the hash of HEAD with the mark at the end. '''
    _change(repo_root, 'python/solver/model_run.py')

    commit_hash = get_run_commit_hash(allow_uncommitted=True, repo_root=str(repo_root))

    assert commit_hash == _git(repo_root, 'rev-parse', 'HEAD') + '-uncommitted'


def test_allow_uncommitted_does_not_mark_a_clean_checkout(repo_root):
    ''' With the override and no uncommitted change, the hash has no mark. '''
    commit_hash = get_run_commit_hash(allow_uncommitted=True, repo_root=str(repo_root))

    assert commit_hash == _git(repo_root, 'rev-parse', 'HEAD')


@pytest.mark.parametrize('allow_uncommitted', [False, True])
def test_folder_that_is_not_a_repository_stops(tmp_path, allow_uncommitted):
    ''' When git gives an error, the error is raised, with or without the override. '''
    with pytest.raises(RunRecordError, match='not a git repository'):
        get_run_commit_hash(allow_uncommitted=allow_uncommitted, repo_root=str(tmp_path))


def test_missing_git_stops(repo_root, monkeypatch):
    ''' When git is not installed, the error says so. '''
    monkeypatch.setenv('PATH', '')

    with pytest.raises(RunRecordError, match='git is not installed'):
        get_run_commit_hash(repo_root=str(repo_root))


def test_username_is_the_git_user_name(repo_root):
    ''' The username is the git user.name, exactly as it is set. '''
    _git(repo_root, 'config', 'user.name', 'Ada Lovelace')

    assert get_run_username(repo_root=str(repo_root)) == 'Ada Lovelace'


@pytest.mark.parametrize('blank_name', [None, '', '   '])
def test_missing_or_blank_username_stops(repo_root, blank_name):
    ''' With no name, or a blank one, the error shows the command that sets it. '''
    if blank_name is not None:
        _git(repo_root, 'config', 'user.name', blank_name)

    with pytest.raises(RunRecordError, match='git config user.name "your-github-handle"'):
        get_run_username(repo_root=str(repo_root))


def test_every_git_call_trusts_the_repo_root(repo_root, monkeypatch):
    ''' Each git command names the repo root as a safe directory, because another user can own it. '''
    commands = []
    real_run = subprocess.run

    def record_and_run(command, **kwargs):
        commands.append(command)
        return real_run(command, **kwargs)  # pylint: disable=subprocess-run-check # the caller sets check

    monkeypatch.setattr(git_commit.subprocess, 'run', record_and_run)
    get_run_commit_hash(repo_root=str(repo_root))

    assert commands
    assert all(f'safe.directory={repo_root}' in command for command in commands)
