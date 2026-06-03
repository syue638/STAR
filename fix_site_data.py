#!/usr/bin/env python
"""
清空 VariantSite 表并重新导入 variant_sites_SPACESUIT.tsv 数据
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'STAR.settings')
django.setup()

from core.models import VariantSite, Project

# 查找 SPACESUIT 项目
projects = Project.objects.all()
print(f"📊 可用的项目: {[p.project_id for p in projects]}")

project = None
for p in projects:
    if 'SPACESUIT' in p.project_id.upper() or 'SUIT' in p.project_id.upper():
        project = p
        break

if not project and projects.exists():
    # 使用第一个项目
    project = projects.first()
    print(f"✓ 使用项目: {project.project_id}")
elif not project:
    print("❌ 找不到任何项目，请先导入 Projects 数据")
    sys.exit(1)

# 清空表
count_before = VariantSite.objects.count()
print(f"📊 清空前: {count_before} 条 VariantSite 记录")
VariantSite.objects.all().delete()
print("✓ 已清空 VariantSite 表")

# 重新导入数据
data_dir = 'data/raw'
tsv_file = os.path.join(data_dir, 'variant_sites_SPACESUIT.tsv')

if not os.path.exists(tsv_file):
    print(f"❌ 找不到 {tsv_file}")
    sys.exit(1)

# 运行导入命令
from core.management.commands.load_data import Command
cmd = Command()
try:
    cmd.load_tsv_variant_sites(tsv_file, project)
    count_after = VariantSite.objects.count()
    print(f"✓ 重新导入完成: {count_after} 条记录")
    
    # 验证 site 字段
    sample_records = VariantSite.objects.filter(site__isnull=False).exclude(site='Unknown').values('pos', 'site')[:5]
    if sample_records:
        print("\n✓ Site 字段现已正确读取:")
        for r in sample_records:
            print(f"  - pos: {r['pos']}, site: {r['site']}")
    else:
        unknown_count = VariantSite.objects.filter(site='Unknown').count()
        print(f"\n⚠️  警告: 仍有 {unknown_count} 条记录的 site 为 'Unknown'")
        print("   请检查 TSV 文件是否包含有效的 site 值")
    
except Exception as e:
    print(f"❌ 导入失败: {e}")
    sys.exit(1)
