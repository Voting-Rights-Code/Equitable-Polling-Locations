''' Tests that the code reads columns with df[CONSTANT], and not as an attribute such as df.id_dest. '''

import ast
import glob
import os

import pytest

from python.solver import constants
from .constants import TESTS_DIR

PYTHON_DIR = os.path.dirname(TESTS_DIR)

# Constants that do not name a column: settings, pandas keywords and values that a column holds
NOT_COLUMN_PREFIXES = (
    'CONFIG_', 'DATA_SOURCE_', 'DB_', 'DEFAULT_', 'DISTANCE_SOURCE_', 'EMPTY_', 'METRIC_', 'PD_', 'SOLVER_', 'UTF8',
)

COLUMN_NAMES = {
    value for name, value in vars(constants).items()
    if name.isupper() and not name.startswith(NOT_COLUMN_PREFIXES)
}


def find_attribute_reads(source: str) -> list[tuple[int, str]]:
    ''' The line number and code of each column that is read as an attribute. '''
    attribute_reads = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Attribute) or node.attr not in COLUMN_NAMES:
            continue
        # Skip two kinds of object that are not data frames:
        # - Solver model: name ends in "model", for example model.matching.
        # - Database table: imported as "models", for example models.Result.id_dest.
        owner = ast.unparse(node.value)
        if owner.endswith('model') or owner.startswith('models.'):
            continue
        attribute_reads.append((node.lineno, ast.unparse(node)))
    return sorted(attribute_reads)


@pytest.mark.parametrize('source, expected', [
    ('result_df.id_dest', [(1, 'result_df.id_dest')]),
    ('self._result_df.id_dest', [(1, 'self._result_df.id_dest')]),
    ('result_df[DISTANCE_ID_DEST]', []),
    ('polling_model.matching', []),
    ('config.driving', []),
    ('models.Result.id_dest', []),
])
def test_find_attribute_reads(source, expected):
    ''' Only a column that is read as an attribute is found. '''
    assert find_attribute_reads(source) == expected


@pytest.mark.parametrize('folder', ['scripts', 'solver', 'tests', 'utils'])
def test_columns_are_read_with_constants(folder):
    ''' No file in the folder reads a column as an attribute. '''
    paths = sorted(glob.glob(os.path.join(PYTHON_DIR, folder, '**', '*.py'), recursive=True))
    assert paths

    attribute_reads = []
    for path in paths:
        with open(path, 'r', encoding='utf-8') as source_file:
            for line_number, code in find_attribute_reads(source_file.read()):
                attribute_reads.append(f'{os.path.relpath(path, PYTHON_DIR)}:{line_number}: {code}')

    assert not attribute_reads, 'Read these columns with df[CONSTANT]:\n' + '\n'.join(attribute_reads)
