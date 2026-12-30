''' Tests for working with penalties '''

# pylint: disable=protected-access,function-redefined

import pandas as pd
import pyomo.environ as pyo

from python.solver.model_run import ModelRun
from python.solver import model_solver
from python.solver import model_penalties
from python.solver.model_penalties import PenalizeModel
from python.solver.model_results import incorporate_result


def test_penalty_selection_false(testing_config_penalty_unused):
    #testing that the penality function works correctly when no penalized sites are MOT chosen
    penalty_run_setup = ModelRun(testing_config_penalty_unused).run_setup
    # penalty_run_setup = model_run.prepare_run(testing_config_penalty_unused)
    model_solver.solve_model(penalty_run_setup.ea_model, testing_config_penalty_unused.time_limit, limits_gap=0.0)
    penalty_result_df = incorporate_result(
        penalty_run_setup.dist_df,
        penalty_run_setup.ea_model,
        testing_config_penalty_unused.log_distance,
    )

    penalty_model = PenalizeModel(penalty_run_setup, penalty_result_df)
    penalty_model.run()
    assert not penalty_model.penalized_selections


def test_penalty_selection_true(testing_config_penalty):
    #testing that the penality function works correctly when no penalized sites are chosen
    penalty_run_setup = ModelRun(testing_config_penalty).run_setup
    # penalty_run_setup = model_run.prepare_run(testing_config_penalty)
    model_solver.solve_model(penalty_run_setup.ea_model, testing_config_penalty.time_limit, limits_gap=0.0)
    penalty_result_df = incorporate_result(
        penalty_run_setup.dist_df,
        penalty_run_setup.ea_model,
        testing_config_penalty.log_distance,
    )

    penalty_model = PenalizeModel(penalty_run_setup, penalty_result_df)
    penalty_model.run()
    assert len(penalty_model.penalized_selections) == 2

def test_kp1(testing_config_keep, testing_config_penalty):
    #get kp value from the keep_config using model_run machinery
    keep_run_setup = ModelRun(testing_config_keep).run_setup
    model_solver.solve_model(keep_run_setup.ea_model, testing_config_keep.time_limit, limits_gap=0.0)
    keep_obj_value = pyo.value(keep_run_setup.ea_model.obj)
    keep_kp = model_penalties.compute_kp(testing_config_keep, keep_run_setup.alpha, keep_obj_value)

    #get kp1 value from the penalize_config using penalty machinery
    penalty_run_setup = ModelRun(testing_config_penalty).run_setup
    model_solver.solve_model(penalty_run_setup.ea_model, testing_config_penalty.time_limit, limits_gap=0.0)
    penalty_result_df = incorporate_result(
        penalty_run_setup.dist_df,
        penalty_run_setup.ea_model,
        testing_config_penalty.log_distance,
    )

    penalty_model = PenalizeModel(penalty_run_setup, penalty_result_df)
    penalty_model.run()
    assert penalty_model.kp1 == keep_kp


def test_kp2(testing_config_exclude, testing_config_penalty):
    #get kp value from the exclue_config using model_run machinery
    exclude_run_setup = ModelRun(testing_config_exclude).run_setup
    model_solver.solve_model(exclude_run_setup.ea_model, testing_config_exclude.time_limit, limits_gap=0.0)
    exclude_obj_value = pyo.value(exclude_run_setup.ea_model.obj)
    exclude_kp = model_penalties.compute_kp(testing_config_exclude, exclude_run_setup.alpha, exclude_obj_value)

    #get kp2 value from the penalize_config using penalty machinery
    penalty_run_setup = ModelRun(testing_config_penalty).run_setup
    model_solver.solve_model(penalty_run_setup.ea_model, testing_config_penalty.time_limit, limits_gap=0.0)
    penalty_result_df = incorporate_result(
        penalty_run_setup.dist_df,
        penalty_run_setup.ea_model,
        testing_config_penalty.log_distance,
    )

    penalty_model = PenalizeModel(penalty_run_setup, penalty_result_df)
    penalty_model.run()
    assert penalty_model.kp2 == exclude_kp


def test_kp_inequalities(testing_config_penalty):
    model_run = ModelRun(testing_config_penalty, True)
    penalize_model = model_run._penalize_model
    penalize_model.run()

    assert penalize_model.kp2 > penalize_model.kp_pen
    assert penalize_model.kp_pen > penalize_model.kp1


def test_final_statistics(testing_config_penalty):
    #fixes the values from logs\20250718113608_testing_config_penalty.yaml.penalty.log
    #assuming that this version is correctly implemented

    model_run = ModelRun(testing_config_penalty)

    penalty_run_setup = model_run.run_setup
    # penalty_run_setup = model_run.prepare_run(testing_config_penalty)
    model_solver.solve_model(penalty_run_setup.ea_model, testing_config_penalty.time_limit, limits_gap=0.0)
    penalty_result_df = incorporate_result(
        penalty_run_setup.dist_df,
        penalty_run_setup.ea_model,
        testing_config_penalty.log_distance,
    )
    penalty_model = PenalizeModel(penalty_run_setup, penalty_result_df)
    penalty_model.run()
    assert round(penalty_model.kp_pen, 2) ==  6243.37
    assert round(penalty_model.optimal_kp, 2) == 5945.84
    assert round(penalty_model.kp1, 2) == 5723.48
    assert round(penalty_model.kp2, 2) == 6339.56
    assert round(penalty_model.penalty, 2) == 308.04


def test_run_closes_penalty_log(testing_config_penalty, tmp_path, monkeypatch):
    ''' The penalty log file is closed, with its statistics written, when run() returns. '''
    monkeypatch.setattr(testing_config_penalty, 'log_file_path', str(tmp_path / 'penalty_run.log'))
    penalize_model = ModelRun(testing_config_penalty, True)._penalize_model
    penalty_log_file = penalize_model._penalty_log_file

    penalize_model.run()

    assert penalty_log_file.closed
    penalty_log = (tmp_path / 'penalty_run.penalty.log').read_text(encoding='utf-8')
    assert 'KP Optimal = 5945.84' in penalty_log
