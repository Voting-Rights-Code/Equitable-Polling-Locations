'''Orchestrate the building of a driving-distance matrix via ORS.

This module contains the batching and retry-on-failure protocols. 
Batching and retries occur by source, not destination, for three reasons:
there are more sources than destinations; sources are census block
centroids that may not sit on a road; and destinations are already
real, road-valid addresses. Each failed source is retried one
origin/destination pair at a time. Furthermore, it drops unroutable
rows, to avoid silent passing of these errors downstream. Finally,
it reshapes the response to the desired long-form output.

The batching, per-source retry, and partial-CSV resume design follows the
driving-distance tooling in dxwils3/geolib (Apache-2.0,
https://github.com/dxwils3/geolib). This module is a reimplementation in
this project's layered structure, not a copy of that code.

External callers should use ``build_distance_matrix``. The other functions
are exposed for testing and for ad-hoc reuse.
'''
import time
from typing import TextIO

import numpy as np
import pandas as pd
import requests

from python.solver.constants import (
    DISTANCE_DISTANCE_M, DISTANCE_DURATION_S, DISTANCE_ID_DEST, DISTANCE_ID_ORIG,
)
from python.utils.ors_client import OrsMatrixError, query_directions, query_matrix
from python.utils.ors_url import directions_url_from_matrix_url


MATRIX_CELL_LIMIT = 2500          # Below ORS's 3500 hard cap, with margin.
MAX_SOURCES_PER_BATCH = 10        # Conservative even for small destination sets.
PER_SOURCE_RETRY_SLEEP_S = 0.1

# Verbosity level constants. The integers 0/1/2 are the public contract
# (set by argparse 'count' in the CLI); these names are internal.
_LEVEL_DEFAULT = 0
_LEVEL_V = 1
_LEVEL_VV = 2

def _emit(message: str, level: int, log_fh: TextIO, verbosity: int) -> None:
    '''Write to ``log_fh`` always; to stdout only if ``level <= verbosity``.

    Args:
        message: The string to emit.
        level: The minimum verbosity required for the message to appear on screen.
            ``_LEVEL_DEFAULT`` (0) is always on screen; ``_LEVEL_V`` (1) needs ``-v``;
            ``_LEVEL_VV`` (2) needs ``-vv``.
        log_fh: Open writable text file handle. The message is always written here,
            regardless of verbosity, then flushed.
        verbosity: Caller's verbosity ceiling. The CLI sets this from ``args.verbose``.
    '''
    log_fh.write(message + '\n')
    log_fh.flush()
    if level <= verbosity:
        print(message)


def get_origins_with_blank_metrics(df: pd.DataFrame) -> set:
    '''Return the set of origin ids that have a null ``distance_m`` or ``duration_s`` on any row.

    A frame with no ``duration_s`` column (a file generated before duration
    existed) counts as blank in that column on every row.

    Args:
        df: A DataFrame with columns ``id_orig``, ``distance_m`` and ``duration_s``.

    Returns:
        A set of ``id_orig`` values whose ``distance_m`` or ``duration_s`` is null
        for at least one destination.
    '''
    distance_and_duration = df.reindex(columns=[DISTANCE_DISTANCE_M, DISTANCE_DURATION_S])
    is_blank = distance_and_duration.isna().any(axis=1)
    return set(df.loc[is_blank, DISTANCE_ID_ORIG])


def matrix_response_to_long_df(source_names, dest_names, distances, durations) -> pd.DataFrame:
    '''Reshape ORS matrix grids into a long ``(id_orig, id_dest, distance_m, duration_s)`` frame.

    Args:
        source_names: Row labels (one per origin).
        dest_names: Column labels (one per destination).
        distances: ``distances[i][j]`` is the distance from ``source_names[i]``
            to ``dest_names[j]``, as returned by ORS.
        durations: ``durations[i][j]`` is the corresponding travel time, along
            the same route, in seconds as returned by ORS; stored unchanged in seconds.

    Returns:
        A long-form DataFrame with columns ``id_orig``, ``id_dest``,
        ``distance_m``, ``duration_s``. ``distance_m`` and ``duration_s`` are
        numeric, also when no pair in the response has a route.
    '''
    rows = []
    for source, distance_row, duration_row in zip(source_names, distances, durations):
        for dest, distance_m, duration_seconds in zip(dest_names, distance_row, duration_row):
            rows.append({
                DISTANCE_ID_ORIG: source,
                DISTANCE_ID_DEST: dest,
                DISTANCE_DISTANCE_M: distance_m,
                DISTANCE_DURATION_S: duration_seconds,
            })
    df = pd.DataFrame(
        rows,
        columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M, DISTANCE_DURATION_S],
    )
    # A response in which every value of a metric is null gives a column of
    # None with dtype object. pandas deprecated the concatenation of such a
    # column with numeric ones.
    df[DISTANCE_DISTANCE_M] = pd.to_numeric(df[DISTANCE_DISTANCE_M])
    df[DISTANCE_DURATION_S] = pd.to_numeric(df[DISTANCE_DURATION_S])
    return df


def _reject_negative_metric_values(df: pd.DataFrame) -> None:
    '''Raise if any ``distance_m`` or ``duration_s`` is negative.

    A negative driving distance or duration is never valid. ORS returns null for a pair that
    has no route (verified on ORS v8.0.0). A negative value shows an error in the
    routing backend, so the run stops here, at generation time, and not later at
    model-run time. A null (NaN) for a pair with no route and a 0 distance are
    both kept.

    Args:
        df: Long-form DataFrame with ``distance_m`` and ``duration_s`` columns.

    Raises:
        ValueError: If any row has a negative ``distance_m`` or ``duration_s``.
    '''
    negative_mask = (df[DISTANCE_DISTANCE_M] < 0) | (df[DISTANCE_DURATION_S] < 0)
    if negative_mask.any():
        offender = df[negative_mask].iloc[0]
        raise ValueError(
            f'{int(negative_mask.sum())} routed pair(s) have a negative distance_m or '
            f'duration_s, which is never a valid travel metric (first: '
            f'{offender[DISTANCE_ID_ORIG]} -> {offender[DISTANCE_ID_DEST]}, '
            f'distance_m={offender[DISTANCE_DISTANCE_M]}, '
            f'duration_s={offender[DISTANCE_DURATION_S]}). A negative value signals a '
            f'routing-backend error; regenerate the driving matrix.'
        )


def concat_nonempty(frames: list[pd.DataFrame]) -> pd.DataFrame:
    '''Concatenate DataFrames, leaving out the empty ones.

    pandas deprecated the concatenation of an empty frame with other frames:
    a later version will let the empty frame change the dtypes of the result.
    Leaving the empty frames out keeps the result the same in every version.

    Args:
        frames: One or more DataFrames with the same columns.

    Returns:
        The non-empty frames concatenated with a new index. If every frame is
        empty, a copy of the first frame, so that the column names are kept.
    '''
    nonempty = [frame for frame in frames if not frame.empty]
    if not nonempty:
        return frames[0].copy()
    return pd.concat(nonempty, ignore_index=True)


def _build_locations_payload(locations, source_ids, dest_ids):
    '''Return ``(loc_coords, source_indices, dest_indices)`` for the ORS body.

    Args:
        locations: Mapping from id to ``[longitude, latitude]``.
        source_ids: Iterable of origin ids in this batch.
        dest_ids: Iterable of destination ids.

    Returns:
        A tuple ``(coords, source_indices, dest_indices)`` ready to hand to
        ``query_matrix``.

    Raises:
        ValueError: When an id is missing from ``locations``.
    '''
    coords = []
    source_indices = []
    for index, source in enumerate(source_ids):
        coord = locations.get(source)
        if coord is None:
            raise ValueError(f"Source id '{source}' not found in locations")
        coords.append(coord)
        source_indices.append(index)

    offset = len(source_ids)
    dest_indices = []
    for index, dest in enumerate(dest_ids):
        coord = locations.get(dest)
        if coord is None:
            raise ValueError(f"Destination id '{dest}' not found in locations")
        coords.append(coord)
        dest_indices.append(index + offset)

    return coords, source_indices, dest_indices


def _batch_size(num_dests: int) -> int:
    '''Return the number of sources per matrix call given destination count.

    Args:
        num_dests: Number of destination ids in the request.

    Returns:
        A positive integer batch size respecting ``MATRIX_CELL_LIMIT`` and
        ``MAX_SOURCES_PER_BATCH``.
    '''
    if num_dests <= 0:
        return MAX_SOURCES_PER_BATCH
    return max(1, min(MATRIX_CELL_LIMIT // num_dests - 1, MAX_SOURCES_PER_BATCH))


def _fetch_one_batch(locations, source_batch, dest_ids, matrix_url):
    '''Fetch one source-batch via the matrix endpoint, return a long-form DataFrame.

    Args:
        locations: Mapping from id to ``[longitude, latitude]``.
        source_batch: Iterable of origin ids in this batch.
        dest_ids: Iterable of destination ids.
        matrix_url: ORS matrix endpoint URL.

    Returns:
        A long-form DataFrame with columns ``id_orig``, ``id_dest``,
        ``distance_m``, ``duration_s``.
    '''
    coords, source_indices, dest_indices = _build_locations_payload(
        locations, source_batch, dest_ids,
    )
    grids = query_matrix(coords, source_indices, dest_indices, matrix_url)
    return matrix_response_to_long_df(
        source_batch, dest_ids, grids['distance'], grids['duration'],
    )


def _retry_sources_individually(failed_sources: list[str],
                                dest_ids: list[str],
                                locations: dict[str, list[float]],
                                matrix_url: str,
                                *,
                                log_fh: TextIO,
                                verbosity: int) -> pd.DataFrame:
    '''For each failed source, query each destination via the directions endpoint.

    Returns a long-form DataFrame of successful single-pair queries.

    Args:
        failed_sources: Origin ids whose matrix batch failed; each is retried per-dest.
        dest_ids: All destination ids to query for each failed source.
        locations: Mapping from id to ``[longitude, latitude]``.
        matrix_url: Matrix URL — the directions URL is derived from it.
        log_fh: Open writable text file handle. Retry events are always written here.
        verbosity: Screen-output ceiling. Retry events emit at ``_LEVEL_VV`` so they
            require ``-vv`` to appear on screen.
    '''
    directions_url = directions_url_from_matrix_url(matrix_url)
    rows = []
    for source in failed_sources:
        _emit(f'retrying source {source} via directions endpoint',
              _LEVEL_VV, log_fh, verbosity)
        time.sleep(PER_SOURCE_RETRY_SLEEP_S)
        for dest in dest_ids:
            try:
                result = query_directions(locations[source], locations[dest], directions_url)
            except requests.exceptions.RequestException:
                _emit(f'directions raised for {source} -> {dest}: skipping',
                      _LEVEL_VV, log_fh, verbosity)
                continue
            if result is None:
                _emit(f'directions returned None for {source} -> {dest}: skipping',
                      _LEVEL_VV, log_fh, verbosity)
                continue
            distance, duration_seconds = result
            rows.append({
                DISTANCE_ID_ORIG: source,
                DISTANCE_ID_DEST: dest,
                DISTANCE_DISTANCE_M: distance,
                DISTANCE_DURATION_S: duration_seconds,
            })
    return pd.DataFrame(
        rows,
        columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M, DISTANCE_DURATION_S],
    )


def build_distance_matrix(*,
                          locations: dict[str, list[float]],
                          source_ids: list[str],
                          dest_ids: list[str],
                          matrix_url: str,
                          log_fh: TextIO,
                          verbosity: int = 0) -> pd.DataFrame:
    '''Build a long-form driving-distance DataFrame for every routable source x dest pair.

    Strategy:
        1. Batch sources into ORS matrix calls capped at ``MATRIX_CELL_LIMIT``
           cells (sources x dests).
        2. On batch failure (``OrsMatrixError``), defer the entire batch to
           per-source single-pair retries via the directions endpoint.
        3. A pair ORS cannot route is dropped. This function does not raise or 
        fail on a drop — the CLI compares requested source_ids against returned 
        id_orig values and fails on any gap.


    Args:
        locations: Mapping from id to ``[longitude, latitude]``.
        source_ids: Iterable of origin ids.
        dest_ids: Iterable of destination ids.
        matrix_url: ORS matrix endpoint URL.
        log_fh: Open writable text file handle for the run log. Per-batch progress
            and retry detail are written here regardless of verbosity.
        verbosity: Screen-output ceiling (0 = quiet default, 1 = ``-v``, 2 = ``-vv``).

    Returns:
        A long-form DataFrame with columns ``id_orig``, ``id_dest``, ``distance_m``, ``duration_s``.

    Raises:
        ValueError: If the routing backend returns a negative distance or duration.
    '''
    source_ids = list(dict.fromkeys(source_ids))   # Dedup, preserve order.
    dest_ids = list(dict.fromkeys(dest_ids))

    #run batches and concatenate
    batch_size = _batch_size(len(dest_ids))
    failed_sources = []
    batch_dfs = []
    for start in range(0, len(source_ids), batch_size):
        batch_start = time.monotonic()
        source_batch = source_ids[start:start + batch_size]
        try:
            batch_dfs.append(_fetch_one_batch(locations, source_batch, dest_ids, matrix_url))
        except OrsMatrixError:
            failed_sources.extend(source_batch)
        elapsed = time.monotonic() - batch_start
        done = min(start + batch_size, len(source_ids))
        _emit(f'{done}/{len(source_ids)}: {elapsed:.2f}s', _LEVEL_V, log_fh, verbosity)

    df = pd.concat(batch_dfs, ignore_index=True) if batch_dfs else pd.DataFrame(
        columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M, DISTANCE_DURATION_S],
    )

    #retry failed sources and concatenate
    if failed_sources:
        retry_df = _retry_sources_individually(
            failed_sources, dest_ids, locations, matrix_url,
            log_fh=log_fh, verbosity=verbosity,
        )
        df = concat_nonempty([df, retry_df])

    # Fail loud on negative distances
    _reject_negative_metric_values(df)

    # Drop null (no-route) rows
    return df.dropna(subset=[DISTANCE_DISTANCE_M]).reset_index(drop=True)


def identify_unmatched_pairs(output_path, source_ids, dest_ids):
    '''Load an existing driving-distance CSV, if one exists, and identify the
    (id_orig, id_dest) pairs from source_ids/dest_ids not yet present in it.
    Runs before the CLI queries ORS for the remaining pairs.

    This function decides only what to send to ORS. It does not decide whether the
    file is complete: the CLI checks that after the fetch.

    A pair counts as present only when its row has both a ``distance_m`` and a
    ``duration_s``. A row with either value blank is fetched again. A file with no
    ``duration_s`` column (generated before duration existed) has every row
    fetched again. If ORS still returns no route, the incomplete row is kept, and
    the CLI reports it.

    A file that lacks the ``distance_m`` or ``duration_s`` column comes back with
    that column added, blank on every row.

    Args:
        output_path: Path to a possibly-existing CSV with columns
            ``id_orig``, ``id_dest``, ``distance_m``, ``duration_s``.
        source_ids: All requested origin ids.
        dest_ids: All requested destination ids.

    Returns:
        A tuple ``(existing_df, remaining_pairs)`` where ``existing_df`` is the
        loaded DataFrame, always with the four columns (empty if the file is
        missing), and ``remaining_pairs``
        is a list of ``(id_orig, id_dest)`` tuples not yet present in the file.
    '''
    try:
        # Force the id columns to str: numeric-looking GEOIDs otherwise load as
        # int64, so the present-pair check below (and the CLI's later
        # drop_duplicates) never match the str source/dest ids.
        existing_df = pd.read_csv(
            output_path,
            dtype={DISTANCE_ID_ORIG: str, DISTANCE_ID_DEST: str},
        )
    except (FileNotFoundError, pd.errors.EmptyDataError):
        existing_df = pd.DataFrame(
            columns=[DISTANCE_ID_ORIG, DISTANCE_ID_DEST, DISTANCE_DISTANCE_M, DISTANCE_DURATION_S],
        )

    # write_output_csv selects both columns, so this frame must have them even when ORS
    # returns no new rows to join to it.
    for metric_column in (DISTANCE_DISTANCE_M, DISTANCE_DURATION_S):
        if metric_column not in existing_df.columns:
            existing_df[metric_column] = np.nan

    is_complete = existing_df[[DISTANCE_DISTANCE_M, DISTANCE_DURATION_S]].notna().all(axis=1)
    present_df = existing_df[is_complete]
    present = set(zip(
        present_df.get(DISTANCE_ID_ORIG, []),
        present_df.get(DISTANCE_ID_DEST, []),
    ))
    all_pairs = [(s, d) for s in source_ids for d in dest_ids]
    remaining = [pair for pair in all_pairs if pair not in present]
    return existing_df, remaining
