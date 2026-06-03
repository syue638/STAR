# core/management/commands/load_data.py
import os
import csv
import pandas as pd
from django.core.management.base import BaseCommand
from django.db import transaction
from core.models import Project, Sample, Gene, SampleVariant, VariantSite, ProteinStability

def clean_str(val, default=''):
    if pd.isna(val) or val is None:
        return default
    s = str(val).strip()
    if s.lower() in ('nan', 'none', 'null', ''):
        return default
    return s

def safe_int(val, default=0):
    try:
        if pd.isna(val) or val is None or str(val).strip().lower() in ('', 'nan', 'none'):
            return default
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default

def safe_float(val, default=0.0):
    try:
        if pd.isna(val) or val is None or str(val).strip().lower() in ('', 'nan', 'none'):
            return default
        return float(str(val).strip())
    except (ValueError, TypeError):
        return default

class Command(BaseCommand):
    help = 'High-Performance dynamic metadata and genomic variant loader with RAM caching'

    def add_arguments(self, parser):
        parser.add_argument('--path', type=str, default='data/raw')

    def handle(self, *args, **options):
        base_path = options['path']
        excel_path = os.path.join(base_path, 'metadata.xlsx')

        if not os.path.exists(excel_path):
            self.stderr.write(f"Excel File missing at: {excel_path}")
            return

        # -------------------------------------------------------------
        # 优化点 1：高性能引擎探测（如已安装 python-calamine 则自动使用，速度极快）
        # -------------------------------------------------------------
        self.stdout.write("Opening Excel file...")
        try:
            xls = pd.ExcelFile(excel_path, engine='calamine' if 'calamine' in pd.compat._optional.VERSIONS else None)
        except Exception:
            xls = pd.ExcelFile(excel_path)

        # 1. 导入 Excel 里的 stat Sheet (注册项目)
        self.stdout.write("Loading 'stat' sheet from Excel...")
        try:
            stat_sheet = next((name for name in xls.sheet_names if name.strip().lower() == 'stat'), None)
            if not stat_sheet:
                self.stderr.write("Critical error: 'stat' sheet not found in metadata.xlsx")
                return

            stat_df = xls.parse(stat_sheet)
        except Exception as e:
            self.stderr.write(f"Failed to read sheet 'stat': {e}")
            return

        stat_df.columns = [clean_str(c).lower() for c in stat_df.columns]
        stat_rows = stat_df.to_dict(orient='records')  # 👈 优化点 2：转换为字典提升循环速度

        with transaction.atomic():
            for row in stat_rows:
                proj_id = clean_str(row.get('source'))
                group = clean_str(row.get('group'), 'Other')
                desc = clean_str(row.get('description'))
                samples = safe_int(row.get('samples'))
                genes = safe_int(row.get('genes'))
                times = safe_int(row.get('times'))

                if not proj_id:
                    continue

                Project.objects.update_or_create(
                    project_id=proj_id,
                    defaults={
                        'group': group,
                        'description': desc,
                        'samples_count': samples,
                        'genes_count': genes,
                        'times_count': times
                    }
                )
        self.stdout.write("Excel Projects metadata registered.")

        # 2. 导入 Excel 里的其他 Source Sheets (样本注册)
        for project in Project.objects.all():
            target_sheet = next((name for name in xls.sheet_names if name.strip().lower() == project.project_id.lower()), None)
            if not target_sheet:
                self.stdout.write(f"No sheet found in metadata.xlsx matching project ID '{project.project_id}'")
                continue

            self.stdout.write(f"Loading samples from matched sheet: {target_sheet}")
            try:
                sheet_df = xls.parse(target_sheet)
                sheet_df.columns = [clean_str(c).lower() for c in sheet_df.columns]

                # 👈 优化点 3：一次性转为字典，不再使用耗时的 iterrows() 循环
                rows_dict = sheet_df.to_dict(orient='records')
                samples_to_create = []

                for row in rows_dict:
                    sample_id = clean_str(row.get('sample'))
                    if not sample_id:
                        continue

                    collect_time = clean_str(row.get('collect time', row.get('collect_time', '')))
                    time_rank = clean_str(row.get('time_rank'))
                    
                    host_val = row.get('host', row.get('host_id', row.get('host id', row.get('subject', ''))))
                    host = clean_str(host_val)
                    
                    sex_val = row.get('host sex', row.get('host_sex', row.get('sex', row.get('gender', ''))))
                    sex = clean_str(sex_val)
                    
                    site_val = row.get('collect site', row.get('collect_site', row.get('site', '')))
                    site = clean_str(site_val)

                    samples_to_create.append(Sample(
                        sample_id=sample_id,
                        project=project,
                        collect_time=collect_time,
                        time_rank=time_rank,
                        host=host,
                        host_sex=sex,
                        collect_site=site
                    ))
                
                # 👈 优化点 4：缩短事务持有时间，快速删除并批量写入
                with transaction.atomic():
                    Sample.objects.filter(project=project).delete()
                    if samples_to_create:
                        Sample.objects.bulk_create(samples_to_create, batch_size=5000)
                
                self.stdout.write(f"Successfully loaded {len(samples_to_create)} samples for {project.project_id}")

            except Exception as e:
                self.stderr.write(f"Failed to load samples from sheet '{target_sheet}': {e}")
                continue

        # 3. 扫描 TSV 文件加载分析数据
        for project in Project.objects.all():
            self.stdout.write(f"Syncing genomic files for source: {project.project_id}")
            Gene.objects.filter(project=project).delete()

            # (A) 基因汇总表
            gene_file = os.path.join(base_path, f"gene_summary_{project.project_id}.tsv")
            if os.path.exists(gene_file):
                try:
                    self.load_tsv_genes(gene_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading genes for {project.project_id}: {e}")

            # (B) 样本横截面突变表
            sv_file = os.path.join(base_path, f"sample_variants_{project.project_id}.tsv")
            if os.path.exists(sv_file):
                try:
                    self.load_tsv_sample_variants(sv_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading sample variants for {project.project_id}: {e}")

            # (C) 变异位点时序轨迹表
            vs_file = os.path.join(base_path, f"variant_sites_{project.project_id}.tsv")
            if os.path.exists(vs_file):
                try:
                    self.load_tsv_variant_sites(vs_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading variant sites for {project.project_id}: {e}")

        # (D) 蛋白 FoldX 突变稳定性表
        self.stdout.write("Checking FoldX stabilities (ddg_*.tsv)...")
        if os.path.exists(base_path):
            for filename in os.listdir(base_path):
                if filename.startswith("ddg_") and filename.endswith(".tsv"):
                    gene_id = filename.replace("ddg_", "").replace(".tsv", "")
                    try:
                        gene = Gene.objects.get(gene_id=gene_id)
                        self.load_tsv_protein_stabilities(os.path.join(base_path, filename), gene)
                    except Gene.DoesNotExist:
                        continue
                    except Exception as e:
                        self.stderr.write(f"Error loading Protein Stability {filename}: {e}")

        self.stdout.write(self.style.SUCCESS("All data sources synchronized successfully."))

    def load_tsv_genes(self, filepath, project):
        genes = []
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                r = {clean_str(k).lower(): v for k, v in row.items()}
                gene_id_val = clean_str(r.get('gene_id') or r.get('gene'))
                if not gene_id_val:
                    continue
                
                genes.append(Gene(
                    gene_id=gene_id_val,
                    project=project,
                    gene_length=safe_int(r.get('gene_length') or r.get('length')),
                    callable_sites=safe_int(r.get('callable_sites') or r.get('callable')),
                    variant_sites=safe_int(r.get('variant_sites') or r.get('variants')),
                    mutation_density=safe_float(r.get('mutation_density') or r.get('density')),
                    ko=clean_str(r.get('ko'), None),
                    l1=clean_str(r.get('l1'), None),
                    l2=clean_str(r.get('l2'), None),
                    l3=clean_str(r.get('l3'), None),
                    description=clean_str(r.get('description'), None),
                    enzymes=clean_str(r.get('enzymes'), None),
                    is_enzyme=clean_str(r.get('is_enzyme')).lower() == 'true'
                ))
        if genes:
            Gene.objects.bulk_create(genes)

    # 👈 优化点 5：补充原先代码中调用了但未定义的方法，防止抛出 AttributeError
    def load_tsv_sample_variants(self, filepath, project):
        records = []
        # 使用内存缓存避免循环查询数据库，极大提升速度
        sample_cache = {s.sample_id: s for s in Sample.objects.filter(project=project)}
        gene_cache = {g.gene_id: g for g in Gene.objects.filter(project=project)}

        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                r = {clean_str(k).lower(): v for k, v in row.items()}
                sample_id_val = clean_str(r.get('sample_id') or r.get('sample'))
                gene_id_val = clean_str(r.get('gene_id') or r.get('gene'))
                if not sample_id_val or not gene_id_val:
                    continue

                sample = sample_cache.get(sample_id_val)
                gene = gene_cache.get(gene_id_val)
                if not sample or not gene:
                    continue

                # 注意：此处字段名需与您的 core.models.SampleVariant 字段一致，若有差异请自行微调
                records.append(SampleVariant(
                    sample=sample,
                    gene=gene,
                    alt_freq=safe_float(r.get('alt_freq') or r.get('frequency') or r.get('freq')),
                    depth=safe_int(r.get('depth') or r.get('dp'))
                ))
        if records:
            with transaction.atomic():
                SampleVariant.objects.filter(sample__project=project).delete()
                SampleVariant.objects.bulk_create(records, batch_size=5000)

    def load_tsv_variant_sites(self, filepath, project):
        records = []
        gene_cache = {g.gene_id: g for g in Gene.objects.filter(project=project)}

        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                r = {clean_str(k).lower(): v for k, v in row.items()}
                gene_id_val = clean_str(r.get('gene_id') or r.get('gene'))
                if not gene_id_val:
                    continue

                gene = gene_cache.get(gene_id_val)
                if not gene:
                    continue

                records.append(VariantSite(
                    gene=gene,
                    pos=safe_int(r.get('pos')),
                    site=clean_str(r.get('site'), 'Unknown'),
                    contig=clean_str(r.get('contig')),
                    host=clean_str(r.get('host'), None),
                    feature_type=clean_str(r.get('feature_type'), 'CDS'),
                    trajectory=clean_str(r.get('trajectory'), 'stable'),
                    base_allele=clean_str(r.get('base_allele')),
                    variant_alleles=clean_str(r.get('variant_alleles')),
                    n_observed=safe_int(r.get('n_observed')),
                    prop_variant=safe_float(r.get('prop_variant')),
                    max_variant_run=safe_int(r.get('max_variant_run')),
                    has_mixed_alleles=clean_str(r.get('has_mixed_alleles')).lower() == 'true',
                    accumulation_score=safe_float(r.get('accumulation_score')),
                    aa_change=clean_str(r.get('aa_change'), None),
                    mutation_type=clean_str(r.get('mutation_type'), 'synonymous')
                ))
        if records:
            VariantSite.objects.bulk_create(records, ignore_conflicts=True)

    def load_tsv_protein_stabilities(self, filepath, gene):
        records = []
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                r = {clean_str(k).lower(): v for k, v in row.items()}
                mutation_val = r.get('mutation') or r.get('mut')
                if not mutation_val:
                    continue

                records.append(ProteinStability(
                    gene=gene,
                    mutation=mutation_val,
                    mutation_type=clean_str(r.get('mutation_type'), 'nonsynonymous'),
                    ddg=safe_float(r.get('ddg')),
                    stability_effect=clean_str(r.get('stability_effect'), 'neutral')
                ))
        if records:
            ProteinStability.objects.filter(gene=gene).delete()
            ProteinStability.objects.bulk_create(records)