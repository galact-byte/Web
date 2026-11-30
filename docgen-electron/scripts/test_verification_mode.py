"""使用真实模板验证互斥文档选择、旧配置和重复生成。"""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BACKEND = os.environ.get("DOCGEN_TEST_BACKEND")
COMMAND = [str(Path(BACKEND).resolve())] if BACKEND else [sys.executable, str(ROOT / "main3.py")]
WAIVER = "13自愿放弃验证测试声明（V4.5）.docx"
AUTHORIZATION = "14验证测试授权书.docx"
COMMON = {"08风险告知与规避方案.docx", "11现场测评授权书.docx", "19测评环境恢复确认表.docx"}


class VerificationModeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="docgen-verification-")
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        shutil.copytree(ROOT / "templates", self.work / "templates")
        shutil.copytree(ROOT / "rules", self.work / "rules")
        self.project = {
            "项目编号": "TEST-001",
            "项目名称": "互斥文档测试项目",
            "单位名称": "测试单位",
            "具体业务名称": "在线业务",
            "系统": [{"系统名称": "测试系统", "系统级别": "三级"}],
        }
        self.output = self.work / "授权文档输出目录"

    def generate(self, mode, data):
        config = self.work / "fixture.json"
        config.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return subprocess.run(
            [*COMMAND, "--mode", mode, "--config", str(config)],
            cwd=self.work, capture_output=True, text=True, encoding="utf-8", timeout=60,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8",
                 "CLIENT_COMPANY": "示例测评公司", "EVAL_CONTACT": "示例联系人", "EVAL_PHONE": "00000000000"},
        )

    def assert_documents(self, directory, selected):
        self.assertEqual({p.name for p in directory.glob("*.docx")}, COMMON | {selected})
        for path in directory.glob("*.docx"):
            with zipfile.ZipFile(path) as doc:
                self.assertIsNone(doc.testzip())
                xml = doc.read("word/document.xml").decode("utf-8")
                self.assertIn("互斥文档测试项目", xml)

    def test_single_project_generates_only_selected_document(self):
        for choice, selected in [("执行验证测试", AUTHORIZATION), ("自愿放弃验证测试", WAIVER)]:
            with self.subTest(choice=choice):
                result = self.generate("1", {**self.project, "验证测试方式": choice})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assert_documents(self.output, selected)

    def test_assessment_generates_exactly_two_documents_with_defaults(self):
        result = self.generate('1', {'项目类型': '安全评估', '单位名称': '示例被测单位'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            {p.name for p in self.output.glob('*.docx')},
            {'安评-07安全评估现场授权书.docx', '安评-自愿放弃验证测试声明.docx'},
        )
        from docx import Document
        for path in self.output.glob('*.docx'):
            doc = Document(path)
            text = '\n'.join(p.text for p in doc.paragraphs)
            self.assertIn('示例被测单位', text)
            self.assertIn('电力监控系统', text)
            self.assertNotIn('（三级）', text)
            self.assertNotIn('{{', text)
            if '声明' in path.name:
                self.assertIn('变电站监控', text)
                self.assertIn('业务不可以中断', text)
                self.assertIn('服务器宕机、系统瘫痪', text)

    def test_legacy_project_defaults_to_waiver(self):
        result = self.generate("1", self.project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assert_documents(self.output, WAIVER)

    def test_batch_projects_use_individual_choices(self):
        projects = [
            {**self.project, "验证测试方式": "执行验证测试"},
            {**self.project, "项目编号": "TEST-002", "验证测试方式": "自愿放弃验证测试"},
            {**self.project, "项目编号": "TEST-003"},
        ]
        result = self.generate("2", {"projects": projects})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for number, selected in [("TEST-001", AUTHORIZATION), ("TEST-002", WAIVER), ("TEST-003", WAIVER)]:
            self.assert_documents(self.output / f"{number}_互斥文档测试项目", selected)

    def test_only_company_is_required_and_batch_directories_remain_distinct(self):
        from docx import Document
        projects = [
            {'单位名称': '示例单位'},
            {'单位名称': '示例单位', '项目类型': '安全评估'},
        ]
        result = self.generate('2', {'projects': projects})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for index, count in [(1, 4), (2, 2)]:
            paths = list((self.output / f'project_{index}_示例单位').glob('*.docx'))
            self.assertEqual(len(paths), count, result.stdout)
            for path in paths:
                self.assertNotIn('{{', '\n'.join(p.text for p in Document(path).paragraphs))

    def test_empty_company_and_invalid_type_fail_before_batch_output(self):
        for company in ['', '   ', None]:
            for mode in ['1', '2']:
                with self.subTest(company=company, mode=mode):
                    invalid = {**self.project, '单位名称': company}
                    data = invalid if mode == '1' else {'projects': [self.project, invalid]}
                    result = self.generate(mode, data)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn('单位名称', result.stdout + result.stderr)
                    self.assertFalse(self.output.exists())
        result = self.generate('1', {**self.project, '项目类型': '无效类型'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('项目类型', result.stdout + result.stderr)
        self.assertFalse(self.output.exists())

    def test_optional_empty_system_rows_do_not_block_assessment_defaults(self):
        from docx import Document
        result = self.generate('1', {
            '单位名称': '示例单位', '项目类型': '安全评估',
            '系统': [{'系统名称': '   ', '系统级别': '三级'}],
        })
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for path in self.output.glob('*.docx'):
            self.assertIn('电力监控系统', '\n'.join(p.text for p in Document(path).paragraphs))

    def test_company_name_cannot_create_invalid_or_nested_output_directories(self):
        result = self.generate('2', {'projects': [{'单位名称': '示例/单位:甲'}]})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(list((self.output / 'project_1_示例_单位_甲').glob('*.docx'))), 4)

    def test_assessment_uses_custom_values_without_system_levels(self):
        from docx import Document
        project = {
            **self.project, '项目类型': '安全评估', '验证测试方式': '执行验证测试',
            '业务影响': '停运', '影响后果': '业务暂停',
            '系统': [{'系统名称': '系统甲', '系统级别': '三级'},
                     {'系统名称': '系统乙', '系统级别': '二级'}],
        }
        result = self.generate('1', project)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        paths = list(self.output.glob('*.docx'))
        self.assertEqual(len(paths), 2)
        for path in paths:
            text = '\n'.join(p.text for p in Document(path).paragraphs)
            self.assertIn('系统甲、系统乙', text)
            self.assertNotIn('（三级）', text)
            if '声明' in path.name:
                self.assertIn('在线业务', text)
                self.assertIn('不可以停运', text)
                self.assertIn('业务暂停', text)

    def test_switching_project_type_archives_previous_documents(self):
        for project_type, expected in [('等保测评', 4), ('安全评估', 2), ('等保测评', 4)]:
            result = self.generate('1', {**self.project, '项目类型': project_type})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(list(self.output.glob('*.docx'))), expected)
        archives = {p.name for p in (self.output / '历史文档').rglob('*.docx')}
        self.assertEqual(len(archives), 6)

    def test_invalid_choice_fails_before_generating_documents(self):
        result = self.generate("1", {**self.project, "验证测试方式": "不支持的方式"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("验证测试方式", result.stdout + result.stderr)
        self.assertFalse(self.output.exists())

    def test_switching_choice_preserves_previous_document_in_history(self):
        for mode in ["1", "2"]:
            with self.subTest(mode=mode):
                directory = self.output if mode == "1" else self.output / "TEST-001_互斥文档测试项目"
                for old_name, choice, selected in [
                    (WAIVER, "执行验证测试", AUTHORIZATION),
                    (AUTHORIZATION, "自愿放弃验证测试", WAIVER),
                ]:
                    directory.mkdir(parents=True, exist_ok=True)
                    old_bytes = f"previous user document: {mode} {old_name}".encode("utf-8")
                    (directory / old_name).write_bytes(old_bytes)
                    project = {**self.project, "验证测试方式": choice}
                    result = self.generate(mode, project if mode == "1" else {"projects": [project]})
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assert_documents(directory, selected)
                    archives = list((directory / "历史文档").rglob(old_name))
                    self.assertTrue(any(p.read_bytes() == old_bytes for p in archives))


if __name__ == "__main__":
    unittest.main()
