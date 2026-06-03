#!/usr/bin/env python
import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'STAR.settings')
django.setup()

from core.models import Project, Sample, Gene, SampleVariant, VariantSite

# Check project data
projects = Project.objects.all()
print(f"Projects: {projects.count()}")
for p in projects:
    print(f"  - {p.project_id}: {p.samples_count} samples, {p.genes_count} genes")

# Check gene data
genes = Gene.objects.all()
print(f"\nGenes: {genes.count()}")
if genes.exists():
    print(f"  First gene: {genes[0].gene_id}")

# Check variant sites
vs = VariantSite.objects.all()
print(f"\nVariant Sites: {vs.count()}")
if vs.exists():
    first_vs = vs[0]
    print(f"  First: gene={first_vs.gene_id}, pos={first_vs.pos}, site={first_vs.site}")
    # Check for "Unknown" values
    unknown_count = VariantSite.objects.filter(site='Unknown').count()
    print(f"  Sites with 'Unknown': {unknown_count}")
