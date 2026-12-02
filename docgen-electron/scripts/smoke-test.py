"""验证实际打包的 Python 后端及随包分发的模板和规则。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile


package_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "dist_setup/win-unpacked").resolve()
resources = package_dir / "resources"
backend = resources / "bin" / "main3.exe"
assert backend.is_file(), f"Missing packaged backend: {backend}"
assert (resources / "app.asar").is_file(), "Missing Electron application archive"
rules = sorted((resources / "rules").glob("*.json"))
assert rules, "No packaged rules"
common = {"08风险告知与规避方案.docx", "11现场测评授权书.docx", "19测评环境恢复确认表.docx"}
waiver = "13自愿放弃验证测试声明（V4.5）.docx"
authorization = "14验证测试授权书.docx"
assessment = {"安评-07安全评估现场授权书.docx", "安评-自愿放弃验证测试声明.docx"}
expected = {"等保测评": common | {waiver, authorization}, "安全评估": assessment}
packaged = {kind: set() for kind in expected}
for rule in rules:
    config = json.loads(rule.read_text(encoding="utf-8"))
    name = config["文档名称"]
    assert (resources / "templates" / name).is_file(), f"Missing template: {name}"
    packaged[config.get("项目类型", "等保测评")].add(name)
assert packaged == expected, f"Unexpected packaged document groups: {packaged}"

project = {
    "项目编号": "CI-001",
    "项目名称": "构建验证项目",
    "单位名称": "构建验证单位",
    "委托单位联系人": "测试联系人",
    "委托单位联系方式": "00000000000",
    "具体业务名称": "测试业务",
    "系统": [{"系统名称": "测试系统", "系统级别": "二级"}],
}
env = {
    **os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
    "CLIENT_COMPANY": "构建验证测评公司", "EVAL_CONTACT": "测试人员", "EVAL_PHONE": "00000000000",
}
with tempfile.TemporaryDirectory(prefix="docgen-smoke-") as temp:
    work = Path(temp)
    shutil.copytree(resources / "templates", work / "templates")
    shutil.copytree(resources / "rules", work / "rules")

    def run(*args):
        result = subprocess.run(
            [str(backend), *args], cwd=work, env=env, capture_output=True,
            text=True, encoding="utf-8", timeout=60,
        )
        print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        return result

    assert run("--help").returncode == 0, "Backend cannot start"
    assert run("--mode", "1", "--config", "missing.json").returncode != 0, "Missing config must fail"
    for mode, config in [
        ("1", project),
        ("1", {**project, "验证测试方式": "执行验证测试"}),
        ("1", {"项目类型": "安全评估", "单位名称": "构建验证单位"}),
        ("2", {"projects": [
            {**project, "验证测试方式": "执行验证测试"},
            {**project, "项目编号": "CI-002", "验证测试方式": "自愿放弃验证测试"},
            {**project, "项目编号": "CI-003", "项目类型": "安全评估"},
        ]}),
    ]:
        (work / "fixture.json").write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        assert run("--mode", mode, "--config", "fixture.json").returncode == 0, f"Mode {mode} failed"
        output = work / "授权文档输出目录"
        directories = [output] if mode == "1" else [
            output / "CI-001_构建验证项目", output / "CI-002_构建验证项目",
            output / "CI-003_构建验证项目",
        ]
        project_configs = [config] if mode == "1" else config["projects"]
        total = 0
        for directory, item in zip(directories, project_configs):
            is_assessment = item.get("项目类型") == "安全评估"
            selected = assessment if is_assessment else common | {
                authorization if item.get("验证测试方式") == "执行验证测试" else waiver
            }
            actual = sorted(path.name for path in directory.glob("*.docx"))
            assert actual == sorted(selected), f"Incomplete output in {directory}: {actual}"
            for name in selected:
                with zipfile.ZipFile(directory / name) as document:
                    assert document.testzip() is None, f"Corrupt document: {name}"
                    assert "word/document.xml" in document.namelist(), f"Invalid Word document: {name}"
                    text = "".join(ET.fromstring(document.read("word/document.xml")).itertext())
                    assert "{{" not in text, f"Unfilled placeholder in {name}"
                    if is_assessment:
                        assert item["单位名称"] in text, f"Missing company in {name}"
                        system = "测试系统" if item.get("系统") else "电力监控系统"
                        assert system in text, f"Missing assessment system in {name}"
                        assert "（二级）" not in text and "（三级）" not in text, name
                        if "声明" in name:
                            assert "业务不可以中断" in text, name
                            assert "服务器宕机、系统瘫痪" in text, name
                    else:
                        assert item["项目名称"] in text, f"Missing project name in {name}"
            total += len(selected)
        shutil.rmtree(output)
        print(f"PASS: mode {mode}, {total} valid documents")

print("PASS: packaged backend, templates, rules and missing-config handling")
