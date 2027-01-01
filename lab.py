"""Portable EX regression, screenshot replay and calibration entry points."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"


def resolve_cases(cases, destination):
    """Keep fixture paths portable in Git and explicit for the product runner."""
    document = json.loads(cases.read_text("utf-8"))

    def resolve(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "path":
                    path = (cases.parent / item).resolve()
                    if not path.is_file():
                        raise FileNotFoundError(path)
                    value[key] = str(path)
                else:
                    resolve(item)
        elif isinstance(value, list):
            for item in value:
                resolve(item)

    resolve(document)
    destination.write_text(json.dumps(document, ensure_ascii=False, indent=2), "utf-8")
    return destination


def run(command, cwd=SOURCE, env=None, output=None):
    command = list(map(str, command))
    print("+", subprocess.list2cmdline(command), flush=True)
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    if output is None:
        subprocess.run(command, cwd=cwd, check=True, env=environment)
        return
    result_path = output / "result.json"
    result = json.loads(result_path.read_text("utf-8")) if result_path.exists() else {"commands": []}
    record = {"command": command, "cwd": str(cwd), "status": "running"}
    result["commands"].append(record)
    result["status"] = "running"
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    started = time.monotonic()
    try:
        with (output / "run.log").open("a", encoding="utf-8") as log:
            log.write("+ " + subprocess.list2cmdline(command) + "\n")
            with subprocess.Popen(command, cwd=cwd, env=environment, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") as process:
                for line in process.stdout:
                    print(line, end="", flush=True)
                    log.write(line)
                    log.flush()
                record["exitCode"] = process.wait()
        if record["exitCode"]:
            raise subprocess.CalledProcessError(record["exitCode"], command)
        record["status"] = "passed"
    except BaseException as error:
        record["status"] = "failed"
        record["error"] = str(error)
        raise
    finally:
        record["seconds"] = round(time.monotonic() - started, 3)
        result["status"] = "failed" if record["status"] == "failed" else "running"
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_fixture_set(folder):
    """Validate portable real-image sets that runners read directly from Lab."""
    folder = folder.resolve()
    manifest = json.loads((folder / "SHA256.json").read_text("utf-8"))
    for name, expected in manifest.items():
        path = (folder / name).resolve()
        if not path.is_relative_to(folder) or digest(path) != expected:
            raise RuntimeError(f"Fixture checksum or path differs: {name}")


def verify_policy_frame_report(path, case):
    report = json.loads(path.read_text("utf-8"))
    rows = report.get("records", [])
    if report.get("inputs_sent") != 0 or len(rows) != 1:
        raise ValueError("Expected one offline policy-frame result")
    row, expected = rows[0], case["expected"]
    if row.get("sha256") != case["sha256"] or row.get("hand_error") is not None:
        raise ValueError("Policy-frame source differs or hand recognition is incomplete")
    if [card["card_id"] for card in row["adapted_hand"]] != expected["card_ids"]:
        raise ValueError("Policy-frame card identities differ")
    for key in ("stamina", "genki", "score"):
        if row["adapted_hud"].get(key) != expected[key]:
            raise ValueError(f"Policy-frame {key} differs")
    if row["upstream_observation"].get("turns_remaining") != expected["remaining"]:
        raise ValueError("Policy-frame remaining turns differ")


def prepare(source=SOURCE):
    manifest = json.loads((ROOT / "fixtures/manifest.json").read_text("utf-8"))
    # Validate the complete overlay before copying anything; never replace edits.
    pairs = []
    for item in manifest["files"]:
        src = ROOT / "fixtures" / item["path"]
        dst = source / "tests/fixtures" / item["path"]
        if not src.resolve().is_relative_to((ROOT / "fixtures").resolve()):
            raise ValueError(f"Fixture path escapes fixtures: {src}")
        if not dst.resolve().is_relative_to((source / "tests/fixtures").resolve()):
            raise ValueError(f"Fixture destination escapes source fixtures: {dst}")
        if digest(src) != item["sha256"]:
            raise RuntimeError(f"Fixture checksum differs: {src}")
        if dst.exists() and digest(dst) != item["sha256"]:
            raise RuntimeError(f"Existing fixture differs; review manually: {dst}")
        pairs.append((src, dst))
    for src, dst in pairs:
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    print(f"Verified/restored {len(pairs)} replay fixtures.")


def source_identity(source):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=source).decode("utf-8").strip()
    untracked = subprocess.check_output(["git", "ls-files", "--others", "--exclude-standard", "-z"], cwd=source)
    untracked_hashes = {name: digest(source / name) for name in untracked.decode("utf-8").split("\0") if name}
    return {
        "sourceCommit": git("rev-parse", "HEAD"),
        "sourceDiffSha256": hashlib.sha256(subprocess.check_output(["git", "diff", "--binary", "HEAD"], cwd=source)).hexdigest(),
        "sourceUntrackedSha256": hashlib.sha256(json.dumps(untracked_hashes, sort_keys=True).encode("utf-8")).hexdigest(),
    }


def provenance(output, source=SOURCE):
    output.mkdir(parents=True, exist_ok=False)
    data = dict(sourcePath=str(source), **source_identity(source),
                sourceChanges=subprocess.check_output(["git", "status", "--porcelain"], cwd=source).decode("utf-8").strip(),
                python=sys.version, command=sys.argv, fixtureManifest=digest(ROOT / "fixtures/manifest.json"))
    data["packages"] = subprocess.check_output([sys.executable, "-m", "pip", "freeze"]).decode("utf-8").splitlines()
    (output / "environment.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def record_native_vectors(output, source):
    vector_path = output / "native-policy-vectors.json"
    data = json.loads(vector_path.read_text("utf-8"))
    cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(cases, list) or not cases:
        raise ValueError("CardRulesUi did not generate nonempty policy vectors")
    original = json.loads((output / "environment.json").read_text("utf-8"))
    current = source_identity(source)
    if any(original.get(key) != value for key, value in current.items()):
        raise ValueError("Source changed while CardRulesUi was running; generate vectors from a stable source revision")
    evidence = {"schemaVersion": 1, **current, "sha256": digest(vector_path), "caseCount": len(cases)}
    (output / "native-policy-provenance.json").write_text(json.dumps(evidence, indent=2), "utf-8")


def verify_native_vectors(vector_path, source):
    evidence_path = vector_path.with_name("native-policy-provenance.json")
    if not evidence_path.is_file():
        raise ValueError("Native vectors need native-policy-provenance.json from a successful Lab CardRulesUi run")
    evidence = json.loads(evidence_path.read_text("utf-8"))
    if evidence.get("schemaVersion") != 1 or evidence.get("sha256") != digest(vector_path):
        raise ValueError("Native vectors checksum or provenance format differs")
    if any(evidence.get(key) != value for key, value in source_identity(source).items()):
        raise ValueError("Native vectors were generated from different source content; rerun Lab CardRulesUi")
    return {"path": str(vector_path), **evidence}


def verify_vector_execution(output, source=None):
    report = ET.parse(output / "junit.xml")
    cases = [case for case in report.iter("testcase") if case.get("name") in
             ("test_native_python_policy_equivalence", "test_native_python_math_equivalence")]
    if len(cases) != 1 or any(cases[0].find(name) is not None for name in ("skipped", "failure", "error")):
        raise ValueError("Required native/Python policy comparison was missing, skipped, or failed")
    oracle_path = source / "tests/fixtures/card_rule_policy_oracle.json" if source else None
    if oracle_path and oracle_path.is_file():
        oracle = json.loads(oracle_path.read_text("utf-8"))
        required = {"test_native_profession_share_round_trip_reaches_python_policy"}
        for group, test in (("policyCases", "test_fixed_policy_expectations"), ("validationCases", "test_fixed_document_validation")):
            required.update(f"{test}[{case['id']}]" for case in oracle[group])
        successful = {case.get("name") for case in report.iter("testcase")
                      if all(case.find(name) is None for name in ("skipped", "failure", "error"))}
        if not required <= successful:
            raise ValueError("Required fixed policy expectations or profession-share checks were missing, skipped, or failed")


def ui_fixture(source, staging, suite):
    """Public defaults only; all test-generated state stays under its output."""
    staging.mkdir(parents=True)
    if suite == "NativeShots":
        shutil.copytree(source / "assets", staging, dirs_exist_ok=True)
    else:
        for name in ("config", "card_library", "data", "lang", "tasks"):
            ignore = shutil.ignore_patterns("card_rules.json") if suite == "CardRulesUi" and name == "config" else None
            shutil.copytree(source / "assets" / name, staging / name, ignore=ignore)
        shutil.copyfile(source / "assets/interface.json", staging / "interface.json")
    if suite == "CardRulesUi":
        (staging / "agent/custom").mkdir(parents=True)
        shutil.copyfile(source / "agent/custom/card_rules.defaults.json", staging / "agent/custom/card_rules.defaults.json")
        shutil.copyfile(source / "assets/config/card_rules.json", staging / "data/card_rules.release.json")
    if suite == "NativeShots":
        custom = staging / "agent/custom"
        custom.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / "agent/custom/drink_catalog.json", custom / "drink_catalog.json")
        config = {"UI.HasCompletedFirstUseTutorial": True, "EnableAutoUpdateResource": False,
                  "EnableAutoUpdateMFA": False, "EnableCheckVersion": False, "AutoConnectAfterRefresh": False,
                  "AutoDetectOnConnectionFailed": False, "BeforeTask": "None"}
        (staging / "config/config.json").write_text(json.dumps(config, indent=2), "utf-8")
        global_config = {"AnnouncementInfo.DoNotShowAgain": "True", "Changelog.DoNotShowAgain": "True", "NoAutoStart": "True"}
        (staging / "appsettings.json").write_text(json.dumps(global_config, indent=2), "utf-8")


def run_ui(args, source, output):
    project = next((source / "tests" / args.suite).glob("*.csproj"))
    runtime = output / "runtime"
    run([args.dotnet, "--info"], cwd=source, output=output)
    run([args.dotnet, "build", project, "-c", "Release", "-o", runtime], cwd=source, output=output)
    assembly = runtime / (project.stem + ".dll")
    command = [args.dotnet, assembly]
    if args.suite == "PortableLayout":
        portable = args.runtime.resolve()
        shutil.copytree(portable / "libs", runtime / "libs")
        for name in ("MFAAvalonia.runtimeconfig.json", "MFAAvalonia.deps.json", "libloader.dll"):
            shutil.copyfile(portable / name, runtime / name)
        evidence = {"path": str(portable), "files": {
            name: digest(portable / name) for name in (
                "libs/MFAAvalonia.Core.dll", "MFAAvalonia.runtimeconfig.json", "MFAAvalonia.deps.json", "libloader.dll")}}
        if (portable / "PORTABLE_BUILD.json").is_file():
            evidence["build"] = json.loads((portable / "PORTABLE_BUILD.json").read_text("utf-8"))
        (output / "portable-input.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), "utf-8")
        command = [args.dotnet, "exec", "--runtimeconfig", runtime / "MFAAvalonia.runtimeconfig.json",
                   "--depsfile", runtime / "MFAAvalonia.deps.json", assembly,
                   source / "native-ui/MFAAvalonia/Assets/Localization"]
    elif args.suite in ("CardRulesUi", "CardListUi", "DrinkUi", "NativeShots"):
        staging = output / "fixture"
        ui_fixture(source, staging, args.suite)
        if args.suite == "CardRulesUi":
            command += [staging, output]
            if args.combo_only:
                command += ["--combo-only"]
        elif args.suite == "CardListUi":
            command += [staging]
        elif args.suite == "DrinkUi":
            command += [source, staging]
        elif args.suite == "NativeShots":
            # AppPaths uses AppContext.BaseDirectory, so put defaults beside the test DLL.
            shutil.copytree(staging, runtime, dirs_exist_ok=True)
            command += [runtime, output, args.script]
    if args.suite == "native_archive_policy":
        command += [output / "archive-policy"]
    run(command, cwd=runtime, output=output)
    if args.suite == "CardRulesUi" and not args.combo_only:
        record_native_vectors(output, source)


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="Source checkout to test (default: pinned source submodule)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare", help="Restore verified replay fixtures into the selected source checkout")
    hif = sub.add_parser("hif-qualifier", help="Compare qualifier decks on the same offline offers")
    hif.add_argument("--output", type=Path, required=True)
    hif.add_argument("--runs", type=int, default=100, help="Paired seeds per career and route")
    hif.add_argument("--seed", type=int, default=0, help="First seed")
    hif.add_argument("--career", default="all", help="好调 / 集中 / 好印象 / 干劲 / 强气 / 全力 / all")
    hif.add_argument("--route", default="all", choices=["all", "score", "ss", "main", "side"])
    hif.add_argument("--scenario", type=Path, help="Optional UTF-8 JSON with fixed offers and loadout")
    opening = sub.add_parser("hif-opening", help="Replay HIF qualifier cards, Da SP and optional retirement screens offline")
    opening.add_argument("--output", type=Path, required=True)
    opening.add_argument("--opening-frames", type=Path, help="Optional private directory with first.png, menu.png and retire.png")
    opening.add_argument("--home", type=Path, help="Idle home screenshot, required with --opening-frames")
    opening.add_argument("--evidence", type=Path, help="Additional private opening frame manifest")
    test = sub.add_parser("test", help="Run all existing Python regressions")
    test.add_argument("--output", type=Path, default=ROOT / "outputs/test")
    test.add_argument("--vectors", type=Path, help="native-policy-vectors.json from CardRulesUi")
    test.add_argument("--require-vectors", action="store_true", help="Fail unless this source revision has verified native policy vectors")
    test.add_argument("pytest_args", nargs=argparse.REMAINDER)
    battle_entry = sub.add_parser("battle-entry", help="Replay real battle entry recognition and offline click targets on Lab frames")
    battle_entry.add_argument("--output", type=Path, required=True)
    battle_entry.add_argument("--feedback", type=Path)
    battle_entry.add_argument("--crop", type=int, nargs=4)
    policy_frame = sub.add_parser("policy-frame", help="Opt-in HIF policy recognition replay with its isolated external Python")
    policy_frame.add_argument("--upstream", type=Path, required=True)
    policy_frame.add_argument("--python", type=Path, required=True)
    policy_frame.add_argument("--output", type=Path, required=True)
    calibrate = sub.add_parser("calibrate", help="Synthetic metric threshold fitting, not YOLO training")
    calibrate.add_argument("--per-mode", type=int, default=400)
    calibrate.add_argument("--output", type=Path, default=ROOT / "outputs/calibration")
    evaluate = sub.add_parser("evaluate-hand", help="Evaluate historical labelled frames with manual card boxes")
    evaluate.add_argument("--output", type=Path, default=ROOT / "outputs/hand-evaluation")
    ui = sub.add_parser("ui", help="Run a native .NET 10 regression harness")
    ui.add_argument("suite", choices=["CardRulesUi", "CardListUi", "DrinkUi", "FocusImages", "native_task_watchdog",
                                     "LiquidBoardTests", "ConfigSaveTests", "native_release_policy", "native_archive_policy",
                                     "NativeShots", "PortableLayout"])
    ui.add_argument("--dotnet", default="dotnet", help=".NET 10 SDK dotnet executable")
    ui.add_argument("--output", type=Path, default=ROOT / "outputs/ui")
    ui.add_argument("--combo-only", action="store_true")
    ui.add_argument("--runtime", type=Path, help="Portable package directory for PortableLayout (read-only input)")
    ui.add_argument("--script", choices=["basic", "all", "sizes", "small", "taskopts", "round4", "round5", "audit", "tutorial",
                                         "probe", "lang:zh-CN", "lang:zh-Hant", "lang:en-US", "lang:ja-JP"],
                    default="basic", help="NativeShots headless test or rendering script")
    check = sub.add_parser("model-check", help="Replay the original native detector on a saved image")
    check.add_argument("--image", type=Path, required=True)
    check.add_argument("--output", type=Path, default=ROOT / "outputs/model-check")
    check.add_argument("extra", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    source = args.source.resolve()
    if not (source / "agent").is_dir():
        parser.error("Source checkout is missing agent; select --source or initialize the source submodule")
    if args.command == "prepare":
        prepare(source)
    elif args.command == "hif-opening":
        if bool(args.opening_frames) != bool(args.home):
            parser.error("--opening-frames and --home must be provided together")
        output = args.output.resolve()
        provenance(output, source)
        command = [sys.executable, ROOT / "tools/replay_hif_opening.py", "--source", source]
        if args.home:
            command += ["--opening-frames", args.opening_frames.resolve(), "--home", args.home.resolve()]
        if args.evidence:
            command += ["--evidence", args.evidence.resolve()]
        run(command, cwd=output, output=output)
    elif args.command == "hif-qualifier":
        if args.scenario and not args.scenario.is_file():
            parser.error("--scenario must name a JSON file")
        if not 1 <= args.runs <= 10000:
            parser.error("--runs must be between 1 and 10000")
        output = args.output.resolve()
        provenance(output, source)
        command = [sys.executable, ROOT / "tools/hif_qualifier.py", "--source", source,
                   "--runs", args.runs, "--seed", args.seed, "--career", args.career, "--route", args.route]
        if args.scenario:
            command += ["--scenario", args.scenario.resolve()]
        run(command, cwd=output, output=output)
    elif args.command == "test":
        if args.require_vectors and not args.vectors:
            parser.error("--require-vectors requires --vectors from Lab CardRulesUi")
        if args.vectors and not args.vectors.is_file():
            parser.error("Native policy vectors file does not exist")
        vector_evidence = None
        if args.vectors:
            try:
                vector_evidence = verify_native_vectors(args.vectors.resolve(), source)
            except (ValueError, OSError) as error:
                parser.error(str(error))
        prepare(source)
        output = args.output.resolve()
        provenance(output, source)
        native_entry = source / "tests/run_battle_entry_recognition.py"
        if native_entry.is_file():
            run([sys.executable, native_entry, "--fixtures", ROOT / "fixtures", "--output", output / "battle-entry"],
                cwd=source, output=output)
            run([sys.executable, ROOT / "tools/check_battle_label.py", "--source", source,
                 "--image", ROOT / "fixtures/hand/20260813-012653-613-battle.png", "--output", output / "battle-label"],
                cwd=source, output=output)
        if vector_evidence:
            (output / "vector-input.json").write_text(json.dumps(vector_evidence, indent=2), "utf-8")
        support_hud = source / "tests/run_support_hud_recognition.py"
        if support_hud.is_file():
            manifests = [ROOT / "fixtures/support-hud/cases.json"]
            manifests += sorted((ROOT / "datasets/local").glob("support-hud-*/cases.json"))
            for cases in manifests:
                resolved = resolve_cases(cases, output / (cases.parent.name + "-cases.json"))
                run([sys.executable, support_hud, "--cases", resolved,
                     "--output", output / cases.parent.name], cwd=source, output=output)
        hif_idol = source / "tests/run_hif_idol_selection_replay.py"
        if hif_idol.is_file():
            fixtures = ROOT / "fixtures/hif-idol-selection"
            verify_fixture_set(fixtures)
            run([sys.executable, hif_idol, "--image", fixtures / "hiro-michinaru.png", "--fixtures", ROOT / "fixtures",
                 "--output", output / "hif-idol-selection"], cwd=source, output=output)
        memory_filter = source / "tests/run_hif_memory_filter_replay.py"
        if memory_filter.is_file():
            fixtures = ROOT / "fixtures/hif-memory-filter"
            verify_fixture_set(fixtures)
            run([sys.executable, memory_filter, "--fixtures", fixtures,
                 "--output", output / "hif-memory-filter.json"], cwd=source, output=output)
        hif_drinks = source / "tools/replay_drink_overflow.py"
        if hif_drinks.is_file():
            fixtures = ROOT / "fixtures/hif-drink-capacity"
            verify_fixture_set(fixtures)
            feedback = (["--feedback", fixtures / "duplicate-vinegar-window.png"]
                        if "'--feedback'" in hif_drinks.read_text(encoding="utf-8") else [])
            negative = (["--non-target", ROOT / "fixtures/hif-selection-route/qualifier-home-confirm.png"]
                        if "'--non-target'" in hif_drinks.read_text(encoding="utf-8") else [])
            run([sys.executable, hif_drinks, "--top", fixtures / "overflow-top.png", "--bottom", fixtures / "overflow-bottom.png",
                 "--output", output / "hif-drink-capacity.json", *feedback, *negative], cwd=source, output=output)
        drink_reward = source / "tools/replay_drink_reward.py"
        if drink_reward.is_file():
            fixtures = ROOT / "fixtures/hif-drink-reward"
            verify_fixture_set(fixtures)
            run([sys.executable, drink_reward, "--image", fixtures / "reward-four-slots-20261014.png",
                 "--output", output / "hif-drink-reward.json"], cwd=source, output=output)
        selection_route = source / "tests/run_hif_selection_replay.py"
        if selection_route.is_file():
            fixtures = ROOT / "fixtures/hif-selection-route"
            verify_fixture_set(fixtures)
            run([sys.executable, selection_route, "--fixtures", fixtures,
                 "--output", output / "hif-selection-route"], cwd=source, output=output)
        if (source / "agent/custom/outing.py").is_file():
            fixtures = ROOT / "fixtures/hif-selection-route"
            verify_fixture_set(fixtures)
            command = [sys.executable, ROOT / "tools/replay_outing.py", "--source", source,
                       "--fixtures", fixtures, "--output", output / "outing.json"]
            for cases in sorted((ROOT / "datasets/local").glob("outing-*/cases.json")):
                command.extend(["--feedback", cases])
            run(command, cwd=source, output=output)
        followup = source / "tests/run_battle_followup_replay.py"
        if followup.is_file():
            fixtures = ROOT / "fixtures/hif-selection-route"
            verify_fixture_set(fixtures)
            run([sys.executable, followup, "--fixtures", fixtures,
                 "--selected", ROOT / "fixtures/card_rules/stuck-game.png",
                 "--output", output / "battle-followup.json"], cwd=source, output=output)
        qualifier_end = source / "tests/run_hif_qualifier_end_replay.py"
        if qualifier_end.is_file():
            fixtures = ROOT / "fixtures/hif-selection-route"
            verify_fixture_set(fixtures)
            run([sys.executable, qualifier_end, "--fixtures", fixtures,
                 "--output", output / "hif-qualifier-end.json"], cwd=source, output=output)
        extra = args.pytest_args
        if extra[:1] == ["--"]:
            extra = extra[1:]
        env = {"CARD_RULE_VECTORS": str(args.vectors.resolve()), "CARD_RULE_REQUIRE_VECTORS": "1"} if args.vectors else {}
        run([sys.executable, "-m", "pytest", "-q", "tests", f"--junitxml={output / 'junit.xml'}",
             f"--basetemp={output / 'pytest-tmp'}", "-o", f"cache_dir={output / 'pytest-cache'}", *extra],
            cwd=source, env=env, output=output)
        if args.require_vectors:
            try:
                verify_vector_execution(output, source)
                verify_native_vectors(args.vectors.resolve(), source)
            except (ValueError, OSError, ET.ParseError) as error:
                result_path = output / "result.json"
                result = json.loads(result_path.read_text("utf-8"))
                result.update(status="failed", error=str(error))
                result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
                raise
    elif args.command == "battle-entry":
        prepare(source)
        output = args.output.resolve()
        provenance(output, source)
        command = [sys.executable, source / "tests/run_battle_entry_recognition.py", "--fixtures", ROOT / "fixtures", "--output", output / "native"]
        if args.feedback:
            if not args.crop:
                parser.error("--feedback requires --crop with the observed game client rectangle")
            command.extend(["--feedback", args.feedback.resolve(), "--crop", *args.crop])
        run(command, cwd=source, output=output)
    elif args.command == "policy-frame":
        runner = source / "tests/run_auto_gakumas_frame_replay.py"
        if not runner.is_file() or not args.python.is_file() or not (args.upstream / "source-provenance.json").is_file():
            parser.error("policy-frame requires the experiment source, installed upstream and its isolated Python")
        fixtures = ROOT / "fixtures/hif-policy-frame"
        verify_fixture_set(fixtures)
        cases = json.loads((fixtures / "cases.json").read_text("utf-8"))["cases"]
        output = args.output.resolve()
        provenance(output, source)
        evidence = {"python": str(args.python.resolve()), "upstream": str(args.upstream.resolve()),
                    "upstreamManifestSha256": digest(args.upstream / "source-provenance.json"),
                    "packages": subprocess.check_output([str(args.python), "-m", "pip", "freeze"]).decode("utf-8").splitlines()}
        (output / "policy-environment.json").write_text(json.dumps(evidence, indent=2), "utf-8")
        for index, case in enumerate(cases):
            report = output / f"frame-{index}.json"
            run([args.python, runner, "--source", args.upstream.resolve(), "--image", fixtures / case["path"],
                 "--plan", case["plan"], "--p-idol-id", case["p_idol_id"], "--output", report], cwd=source, output=output)
            try:
                verify_policy_frame_report(report, case)
            except (ValueError, KeyError) as error:
                result_path = output / "result.json"
                result = json.loads(result_path.read_text("utf-8"))
                result.update(status="failed", error=str(error))
                result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
                raise
        detail_runner = source / "tests/run_auto_gakumas_detail_replay.py"
        inventory_runner = source / "tests/run_policy_inventory_replay.py"
        corpus_runner = source / "tests/run_auto_gakumas_details_corpus.py"
        if corpus_runner.is_file():
            corpus = ROOT / "fixtures/hif-main-details"
            verify_fixture_set(corpus)
            run([args.python, corpus_runner, "--source", args.upstream.resolve(),
                 "--fixtures", corpus, "--output", output / "main-card-details.json"],
                cwd=source, output=output)
        if inventory_runner.is_file():
            inventory = ROOT / "fixtures/hif-main-inventory"
            verify_fixture_set(inventory)
            run([args.python, inventory_runner, "--source", args.upstream.resolve(),
                 "--fixtures", inventory, "--output", output / "main-inventory.json"],
                cwd=source, output=output)
        if detail_runner.is_file():
            selection = ROOT / "fixtures/hif-selection-route"
            verify_fixture_set(selection)
            run([args.python, detail_runner, "--source", args.upstream.resolve(),
                 "--fixtures", selection, "--output", output / "current-card-effects.json"],
                cwd=source, output=output)
            run([args.python, source / "tests/run_auto_gakumas_hand_replay.py", "--source", args.upstream.resolve(),
                 "--fixtures", ROOT / "fixtures", "--output", output / "complete-hands.json"],
                cwd=source, output=output)
            run([args.python, "-m", "pytest", "tests/test_auto_gakumas_hud.py", "tests/test_auto_gakumas_state.py", "-q"],
                env={"AUTOGAKUMAS_LAB": str(ROOT), "AUTOGAKUMAS_SOURCE": str(args.upstream.resolve())},
                cwd=source, output=output)
    elif args.command == "calibrate":
        output = args.output.resolve()
        provenance(output, source)
        run([sys.executable, source / "tools/train_hand_identity.py", "--per-mode", args.per_mode,
             "--output", output / "calibration.json", "--report", output / "report.json"], cwd=source, output=output)
    elif args.command == "evaluate-hand":
        output = args.output.resolve()
        provenance(output, source)
        run([sys.executable, source / "tools/evaluate_hand_identity.py", ROOT / "fixtures/hand",
             "--output", output / "report.json"], cwd=source, output=output)
    elif args.command == "ui":
        if args.combo_only and args.suite != "CardRulesUi":
            parser.error("--combo-only is only supported by CardRulesUi")
        if args.script != "basic" and args.suite != "NativeShots":
            parser.error("--script is only supported by NativeShots")
        if args.suite == "PortableLayout" and (not args.runtime or not (args.runtime / "libs/MFAAvalonia.Core.dll").is_file()):
            parser.error("PortableLayout requires --runtime with a built portable package")
        if args.runtime and args.suite != "PortableLayout":
            parser.error("--runtime is only supported by PortableLayout")
        if len(list((source / "tests" / args.suite).glob("*.csproj"))) != 1:
            parser.error(f"The selected source does not provide the {args.suite} test project")
        output = args.output.resolve()
        provenance(output, source)
        try:
            run_ui(args, source, output)
        except BaseException as error:
            result_path = output / "result.json"
            result = json.loads(result_path.read_text("utf-8")) if result_path.exists() else {"commands": []}
            result.update(status="failed", error=str(error))
            result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
            raise
    elif args.command == "model-check":
        extra = args.extra[1:] if args.extra[:1] == ["--"] else args.extra
        output = args.output.resolve()
        provenance(output, source)
        # Toolkit.init_option(".") owns native configuration and logs in its working directory.
        run([sys.executable, source / "tools/check_cards_model.py", source / "assets/resource/base",
             "--image", args.image.resolve(), *extra], cwd=output, output=output)
    if args.command != "prepare":
        result_path = output / "result.json"
        result = json.loads(result_path.read_text("utf-8"))
        result["status"] = "passed"
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")


if __name__ == "__main__":
    main()
