import subprocess

import pytest

import ontoweaver
from ontoweaver.ontoweave import load_config_input, parse_data_map

CONFIG = """
- data.csv:
    decimal: ","
    dtype:
        A: string
        B: Int64
- other.csv:
    sep: ";"
- bare.csv:
"""


@pytest.fixture
def config_file(tmp_path):
    path = tmp_path / "input.yaml"
    path.write_text(CONFIG)
    return str(path)


def test_config_input_gives_the_parameters_of_its_data_file(config_file):
    config = load_config_input(config_file)

    assert parse_data_map("data.csv:map.yaml", config) == (
        "data.csv", "map.yaml", {"decimal": ",", "dtype": {"A": "string", "B": "Int64"}})
    assert parse_data_map("bare.csv:map.yaml", config) == ("bare.csv", "map.yaml", {})
    assert parse_data_map("unknown.csv:map.yaml", config) == ("unknown.csv", "map.yaml", {})


def test_json_parameters_take_precedence(config_file):
    config = load_config_input(config_file)

    _, _, kwargs = parse_data_map('data.csv{"decimal":".","sep":"|"}:map.yaml', config)
    assert kwargs == {"decimal": ".", "sep": "|", "dtype": {"A": "string", "B": "Int64"}}
    # The configuration itself is left as is, for the next mapping on the same data.
    assert config["data.csv"]["decimal"] == ","


def test_the_default_file_is_optional(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    default = ontoweaver.ontoweave.DEFAULT_CONFIG_INPUT
    assert load_config_input(default) == {}
    (tmp_path / default).write_text(CONFIG)
    assert load_config_input(default)["other.csv"] == {"sep": ";"}


def test_an_asked_file_must_exist(tmp_path):
    with pytest.raises(SystemExit) as error:
        load_config_input(str(tmp_path / "absent.yaml"))
    assert error.value.code == ontoweaver.exceptions.FileError.code


@pytest.mark.parametrize("content", ["data.csv: {sep: ','}", "- data.csv", "- data.csv: ','", "data.csv"])
def test_a_file_of_another_form_is_refused(tmp_path, content):
    path = tmp_path / "input.yaml"
    path.write_text(content)
    with pytest.raises(SystemExit) as error:
        load_config_input(str(path))
    assert error.value.code == ontoweaver.exceptions.ConfigError.code


def test_ontoweave_loads_the_data_with_the_config_input(tmp_path):
    source = "./tests/loader_params"
    data = tmp_path / "data.txt"
    with open(f"{source}/data.tsv") as fd:
        data.write_text(fd.read().replace("\t", "|"))
    config = tmp_path / "input.yaml"
    config.write_text(f'- {data}:\n    sep: "|"\n')

    def ontoweave(*args):
        return subprocess.run([
            "ontoweave", f"{data}:{source}/mapping.yaml",
            "--biocypher-config", f"{source}/biocypher_config.yaml",
            "--auto-schema", str(tmp_path / "schema.yaml"), "--auto-schema-overwrite", *args,
        ], capture_output=True, text=True)

    assert ontoweave().returncode != 0
    done = ontoweave("--config-input", str(config))
    assert done.returncode == 0, done.stderr
