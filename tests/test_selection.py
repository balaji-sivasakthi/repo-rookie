import pytest
from reporookie import parse_selection, resolve_selection


def make_repos(names):
    reps = []
    for name in names:
        owner = 'me'
        reps.append({'name': name, 'full_name': f'{owner}/{name}', 'private': False})
    return reps


def test_parse_selection_ranges_and_all():
    assert parse_selection('1,3-4', 5) == [1, 3, 4]
    assert parse_selection('all', 3) == [1, 2, 3]
    assert parse_selection('a', 2) == [1, 2]


def test_resolve_selection_by_index_and_name():
    repos = make_repos(['alpha', 'beta', 'gamma', 'delta'])
    assert resolve_selection('1', repos) == [1]
    assert resolve_selection('alpha', repos) == [1]
    assert resolve_selection('me/alpha', repos) == [1]
    assert resolve_selection('beta,gamma', repos) == [2,3]


def test_resolve_selection_partial_and_suffix():
    repos = make_repos(['foo', 'bar', 'baz-thing'])
    assert resolve_selection('baz', repos) == [3]
    # suffix match owner/name
    assert resolve_selection('me/foo', repos) == [1]


def test_resolve_selection_invalid_raises():
    repos = make_repos(['x'])
    with pytest.raises(ValueError):
        resolve_selection('nope', repos)
