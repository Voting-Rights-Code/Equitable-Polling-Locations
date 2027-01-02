''' Finds the git commit and the git user name to record for a model run. '''

import subprocess

from .directory_constants import PROJECT_ROOT_DIR

CODE_FOLDER = 'python'
'''
Any uncommitted file in this folder counts, and no other file does. All the project code that a
model run uses is here, and only the commit records it. The database records the config of a run.
'''

UNCOMMITTED_SUFFIX = '-uncommitted'
''' Added to the hash of a run whose code does not match the commit. '''


class RunRecordError(RuntimeError):
    ''' The commit or the username of a run is not known, or the commit would not match the code of the run. '''


def _run_git(repo_root: str, *git_args: str) -> str:
    '''Run git and return its output.

    Args:
        repo_root: The root folder of the repository.
        git_args: The git command and its arguments.

    Returns:
        What git printed, without the line end after the last line.

    Raises:
        RunRecordError: If git is not installed, or gives an error.
    '''
    # Git refuses to read a repository that another user owns. That is the case in the
    # new container that run.py starts, where the project folder can belong to root.
    command = ['git', '-c', f'safe.directory={repo_root}', '-C', repo_root, *git_args]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError as error:
        raise RunRecordError('Cannot record who made this run and from which commit: git is not installed.') from error

    if result.returncode != 0:
        raise RunRecordError(
            f'Cannot record who made this run and from which commit. Git says:\n{result.stderr.strip()}'
        )

    return result.stdout.rstrip('\n')


def get_run_commit_hash(allow_uncommitted: bool=False, repo_root: str=PROJECT_ROOT_DIR) -> str:
    '''Return the commit hash to record for a model run.

    A hash that does not match the code of the run is worse than no hash. So a changed,
    staged, deleted or new file in CODE_FOLDER raises an error, unless the caller allows it.

    Args:
        allow_uncommitted: If True, uncommitted changes add UNCOMMITTED_SUFFIX to the
            hash and do not raise an error.
        repo_root: The root folder of the repository.

    Returns:
        The full hash of the current commit, with UNCOMMITTED_SUFFIX if it applies.

    Raises:
        RunRecordError: If there are uncommitted changes that are not allowed, or if
            git cannot answer.
    '''
    commit_hash = _run_git(repo_root, 'rev-parse', 'HEAD')
    # A git setting can hide new files from the status, so ask for all of them.
    uncommitted_changes = _run_git(
        repo_root, '--no-optional-locks', 'status', '--porcelain', '--untracked-files=all', '--', CODE_FOLDER,
    )

    if not uncommitted_changes:
        return commit_hash

    if not allow_uncommitted:
        raise RunRecordError(
            f'These files in {CODE_FOLDER}/ have uncommitted changes:\n{uncommitted_changes}\n'
            'Commit and push them, so that the database records the code of this run, and other people can find it. '
            'To test code that is not committed, use -o csv to write local files, or --allow-uncommitted to write to '
            'a scratch database.'
        )

    return commit_hash + UNCOMMITTED_SUFFIX


def get_run_username(repo_root: str=PROJECT_ROOT_DIR) -> str:
    '''Return the name of the person who makes a model run: the git user.name.

    The operating system user is not useful, because it is vscode for every person in the container.

    Args:
        repo_root: The root folder of the repository.

    Returns:
        The git user.name, as it is set. Git does not check that it is a GitHub handle.

    Raises:
        RunRecordError: If the name is missing or blank, or if git cannot answer.
    '''
    # Without --default, git gives an error with no message when the name is missing.
    username = _run_git(repo_root, 'config', '--default', '', '--get', 'user.name').strip()

    if not username:
        raise RunRecordError(
            'Cannot record who made this run: git has no user name. Set it one time in the project folder:\n'
            '    git config user.name "your-github-handle"'
        )

    return username
