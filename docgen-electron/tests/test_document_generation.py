"""验证内置模板经真实命令行生成后的填写栏和文字颜色。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from docx import Document


ROOT = Path(__file__).resolve().parents[1]
# 分行填写栏保留适中留白；13 的两项位于同一行，使用较短留白。
HEADER_SPACES = {
    '08': {'项目编号': 6, '项目名称': 6},
    '11': {'项目编号': 6, '项目名称': 6},
    '13': {'项目编号': 4, '项目名称': 4},
    '14': {'项目编号': 6, '项目名称': 6},
}


def underlined_spans(paragraph):
    spans = []
    for run in paragraph.runs:
        if run.underline:
            if spans and spans[-1][0]:
                spans[-1] = (True, spans[-1][1] + run.text)
            else:
                spans.append((True, run.text))
        elif run.text:
            spans.append((False, run.text))
    return [text for underlined, text in spans if underlined]


class DocumentGenerationTests(unittest.TestCase):
    def test_templates_do_not_carry_personal_metadata(self):
        personal_fields = {'creator', 'lastModifiedBy', 'Company', 'Manager', 'identifier'}
        account_properties = {'KSOTemplateDocerSaveRecord', 'commondata', 'ICV'}
        for template in sorted((ROOT / 'templates').glob('*.docx')):
            with self.subTest(template=template.name), zipfile.ZipFile(template) as archive:
                for part in ('docProps/core.xml', 'docProps/app.xml', 'docProps/custom.xml'):
                    if part not in archive.namelist():
                        continue
                    for node in ET.fromstring(archive.read(part)).iter():
                        if node.tag.rsplit('}', 1)[-1] in personal_fields:
                            self.assertFalse((node.text or '').strip(),
                                             f'{part} 不应保留个人或单位元数据')
                        self.assertNotIn(node.attrib.get('name'), account_properties,
                                         f'{part} 不应保留账户或设备标识')

    def generate(self, fields):
        workspace = tempfile.TemporaryDirectory(prefix='docgen-template-test-')
        self.addCleanup(workspace.cleanup)
        folder = Path(workspace.name)
        shutil.copy2(ROOT / 'main3.py', folder)
        for name in ('templates', 'rules'):
            shutil.copytree(ROOT / name, folder / name)
        info = {
            '项目编号': 'TEST-001',
            '项目名称': '示例项目',
            '单位名称': '示例被测单位',
            '系统': [{'系统名称': '示例系统', '系统级别': '三级'}],
            '具体业务名称': '示例业务',
            **fields,
        }
        (folder / 'input.json').write_text(
            json.dumps(info, ensure_ascii=False), encoding='utf-8')
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', 'main3.py', '--mode', '1',
             '--config', 'input.json'],
            cwd=folder, env={**os.environ, 'CLIENT_COMPANY': '示例测评公司'},
            capture_output=True, encoding='utf-8', timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        outputs = sorted((folder / '授权文档输出目录').glob('*.docx'))
        self.assertEqual(len(outputs), 4, result.stdout)
        return outputs

    def test_header_underlines_keep_reserved_spaces_with_filled_or_empty_fields(self):
        for fields in (
            {},
            {'验证测试方式': '执行验证测试'},
            {'项目编号': '', '项目名称': ''},
            {'项目编号': 'TEST-202612345',
             '项目名称': '示例信息技术有限公司综合服务系统、采购与供应链管理系统网络安全等级保护测评服务项目'},
        ):
            for output in self.generate(fields):
                expected = HEADER_SPACES.get(output.name[:2])
                if not expected:
                    continue
                doc = Document(output)
                for key, count in expected.items():
                    with self.subTest(template=output.name, field=key, values=fields):
                        paragraph = next(p for p in doc.paragraphs if key + '：' in p.text)
                        value = fields.get(key, 'TEST-001' if key == '项目编号' else '示例项目')
                        self.assertIn(value + ' ' * count, underlined_spans(paragraph))
                        self.assertNotIn('{{', paragraph.text)

    def test_unit_name_uses_body_text_color(self):
        for output in self.generate({}):
            doc = Document(output)
            for paragraph in doc.paragraphs:
                for run in paragraph.runs:
                    if '示例被测单位' not in run.text:
                        continue
                    with self.subTest(template=output.name):
                        colors = run._r.xpath('./w:rPr/w:color/@w:val')
                        self.assertTrue(
                            not colors or colors == ['auto'] or colors == ['000000'],
                            f'单位名称颜色应与正文一致，实际为 {colors}',
                        )


if __name__ == '__main__':
    unittest.main()
