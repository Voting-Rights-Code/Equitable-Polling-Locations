"""Tests that every tracked config template generates configs that load."""
import glob
import os

import pytest

from python.scripts.auto_generate_config import generate_configs, load_base_config
from python.solver.model_config import PollingModelConfig
from python.utils.directory_constants import CONFIG_BASE_DIR

# E2E runs with --keep-e2e-outputs leave untracked config sets named e2e_<id> under the
# configs folder. They are session outputs, not tracked templates.
E2E_OUTPUT_PREFIX = 'e2e_'

# Strict, so that a template that starts to work fails the test until its entry is removed here.
KNOWN_BROKEN_TEMPLATES = {
    os.path.join(
        'DeKalb_County_GA_no_bg_school_configs_driving_pre_EV_2024',
        'DeKalb_GA_no_bg_school_15.yaml_template',
    ): pytest.mark.xfail(
        strict=True,
        raises=KeyError,
        reason='Template has no field_to_vary or new_range.',
    ),
    os.path.join('template_configs', 'config_template_example.yaml_template'): pytest.mark.xfail(
        strict=True,
        raises=ValueError,
        reason='Example to copy into its own folder first; its config_set does not match its folder.',
    ),
}


def _relative_template_path(template_path: str) -> str:
    """Return a template path relative to the configs folder.

    Args:
        template_path: Absolute path of a template file.

    Returns:
        The path relative to ``CONFIG_BASE_DIR``.
    """
    return os.path.relpath(template_path, CONFIG_BASE_DIR)


def _template_params() -> list:
    """Collect every template under the configs folder as a test parameter.

    Returns:
        One ``pytest.param`` for each template, marked as an expected failure if it is a known
        broken template.
    """
    template_paths = sorted(
        glob.glob(os.path.join(CONFIG_BASE_DIR, '**', '*.yaml_template'), recursive=True)
    )
    params = []
    for template_path in template_paths:
        relative_path = _relative_template_path(template_path)
        if relative_path.startswith(E2E_OUTPUT_PREFIX):
            continue
        marks = []
        if relative_path in KNOWN_BROKEN_TEMPLATES:
            marks.append(KNOWN_BROKEN_TEMPLATES[relative_path])
        params.append(pytest.param(template_path, id=relative_path, marks=marks))
    return params


def test_templates_are_found():
    """The search finds at least one template, because pytest only skips an empty parameter list."""
    assert _template_params(), f'No templates found under {CONFIG_BASE_DIR}'


@pytest.mark.parametrize('template_path', _template_params())
def test_template_generates_configs_that_load(template_path, tmp_path):
    """Each template generates configs, and each generated config loads."""
    config_set = load_base_config(template_path)['config_set']
    output_dir = tmp_path / config_set
    output_dir.mkdir()

    generate_configs(template_path, config_base_dir=str(tmp_path))

    generated_paths = sorted(output_dir.glob('*.yaml'))
    assert generated_paths, f'{template_path} generated no configs'
    for generated_path in generated_paths:
        PollingModelConfig.load_config(str(generated_path))
