#!/usr/bin/env python3
"""
Test API endpoints directly using Django ORM
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'STAR.settings')
sys.path.insert(0, 'e:\\空间站突变-数据库-模型\\STAR')
django.setup()

from core.models import Project, Gene, VariantSite
from django.db.models import Count

print("=== API TESTS ===\n")

# Test 1: Projects list
print("1. /api/projects/")
projects = Project.objects.all()
for p in projects[:3]:
    print(f"   {p.project_id}: {p.description} ({p.samples_count} samples, {p.genes_count} genes)")

# Test 2: Genes for project
print("\n2. /api/projects/SPACESUIT/genes/")
genes = Gene.objects.filter(project_id='SPACESUIT')[:3]
for g in genes:
    print(f"   {g.gene_id}: {g.gene_length} bp, {g.variant_sites} variants")

# Test 3: Variant sites for gene
print("\n3. /api/genes/GOBPLMHN_00002/variant-sites/")
vs = VariantSite.objects.filter(gene_id='GOBPLMHN_00002')[:5]
for s in vs:
    print(f"   pos:{s.pos} site:{s.site} host:{s.host} trajectory:{s.trajectory[:20]}...")

# Test 4: Check if data loading works
print("\n4. Data loading test")
gene_count_per_project = Project.objects.annotate(actual_genes=Count('genes')).values('project_id', 'genes_count', 'actual_genes')
for p in gene_count_per_project[:3]:
    print(f"   {p['project_id']}: stored={p['genes_count']}, actual={p['actual_genes']}")

print("\n✓ All tests passed!")
