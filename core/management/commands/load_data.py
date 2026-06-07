# core/management/commands/load_data.py
import os
import csv
import pandas as pd
from django.core.management.base import BaseCommand
from django.db import transaction
from core.models import (
    Project, Sample, Gene, SampleVariant, VariantSite, ProteinStability, 
    TaxonAbundance, GlobalTaxonAbundance, KeggAbundance, 
    DrugClassAbundance, ResistanceMechanismAbundance
)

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

        # 1. 导入 Excel 里的 stat Sheet (注册项目)
        self.stdout.write("Loading 'stat' sheet from Excel...")
        try:
            xls = pd.ExcelFile(excel_path)
            stat_sheet = None
            for name in xls.sheet_names:
                if name.strip().lower() == 'stat':
                    stat_sheet = name
                    break

            if not stat_sheet:
                self.stderr.write("Critical error: 'stat' sheet not found in metadata.xlsx")
                return

            stat_df = pd.read_excel(excel_path, sheet_name=stat_sheet)
        except Exception as e:
            self.stderr.write(f"Failed to read sheet 'stat': {e}")
            return

        stat_df.columns = [clean_str(c).lower() for c in stat_df.columns]

        with transaction.atomic():
            for _, row in stat_df.iterrows():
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
            target_sheet = None
            for name in xls.sheet_names:
                if name.strip().lower() == project.project_id.lower():
                    target_sheet = name
                    break

            if not target_sheet:
                self.stdout.write(f"No sheet found in metadata.xlsx matching project ID '{project.project_id}'")
                continue

            self.stdout.write(f"Loading samples from matched sheet: {target_sheet}")
            try:
                sheet_df = pd.read_excel(excel_path, sheet_name=target_sheet)
                sheet_df.columns = [clean_str(c).lower() for c in sheet_df.columns]

                samples_to_create = []
                with transaction.atomic():
                    Sample.objects.filter(project=project).delete()
                    for _, row in sheet_df.iterrows():
                        sample_id = clean_str(row.get('sample'))
                        collect_time = clean_str(row.get('collect time', row.get('collect_time', '')))
                        time_rank = clean_str(row.get('time_rank'))
                        
                        host_val = row.get('host', row.get('host_id', row.get('host id', row.get('subject', ''))))
                        host = clean_str(host_val)
                        
                        sex_val = row.get('host sex', row.get('host_sex', row.get('sex', row.get('gender', ''))))
                        sex = clean_str(sex_val)
                        
                        site_val = row.get('collect site', row.get('collect_site', row.get('site', '')))
                        site = clean_str(site_val)

                        if not sample_id:
                            continue

                        samples_to_create.append(Sample(
                            sample_id=sample_id,
                            project=project,
                            collect_time=collect_time,
                            time_rank=time_rank,
                            host=host,
                            host_sex=sex,
                            collect_site=site
                        ))
                    if samples_to_create:
                        Sample.objects.bulk_create(samples_to_create)
            except Exception as e:
                self.stderr.write(f"Failed to load samples from sheet '{target_sheet}': {e}")
                continue

        # 3. 同步测序文件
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

            # (B) GFF 注释物理区间解析
            gff_file = os.path.join(base_path, f"{project.project_id}.gff")
            if os.path.exists(gff_file):
                try:
                    self.load_gff_file(gff_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading GFF structure for {project.project_id}: {e}")

            # (C) 样本横截面突变表
            sv_file = os.path.join(base_path, f"sample_variants_{project.project_id}.tsv")
            if os.path.exists(sv_file):
                try:
                    self.load_tsv_sample_variants(sv_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading sample variants for {project.project_id}: {e}")

            # (D) 变异位点时序轨迹表
            vs_file = os.path.join(base_path, f"variant_sites_{project.project_id}.tsv")
            if os.path.exists(vs_file):
                try:
                    self.load_tsv_variant_sites(vs_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading variant sites for {project.project_id}: {e}")

            # (E) Bracken 物种丰度谱表加载
            bracken_file = os.path.join(base_path, f"bracken_{project.project_id}.tsv")
            if os.path.exists(bracken_file):
                try:
                    self.load_tsv_bracken(bracken_file, project)
                except Exception as e:
                    self.stderr.write(f"Error loading Bracken abundance for {project.project_id}: {e}")

        # 4. 载入全局物种丰度数据 (taxonomy_abundance.tsv)
        tax_file = os.path.join(base_path, 'taxonomy_abundance.tsv')
        if os.path.exists(tax_file):
            self.stdout.write("Loading global taxonomy abundance from taxonomy_abundance.tsv...")
            try:
                GlobalTaxonAbundance.objects.all().delete()
                tax_df = pd.read_csv(tax_file, sep='\t')
                records = []
                for _, row in tax_df.iterrows():
                    records.append(GlobalTaxonAbundance(
                        source=clean_str(row.get('source')),
                        taxon_level=clean_str(row.get('level')).upper(),
                        taxon_name=clean_str(row.get('name')),
                        abundance=safe_float(row.get('abundance'))
                    ))
                if records:
                    GlobalTaxonAbundance.objects.bulk_create(records, batch_size=4000)
                self.stdout.write(f"Loaded {len(records)} global taxonomy rows.")
            except Exception as e:
                self.stderr.write(f"Error loading global taxonomy: {e}")

        # 5. 载入全局 KEGG 功能代谢通路数据 (kegg_abundance.tsv)
        kegg_file = os.path.join(base_path, 'kegg_abundance.tsv')
        if os.path.exists(kegg_file):
            self.stdout.write("Loading global KEGG metabolic pathways from kegg_abundance.tsv...")
            try:
                KeggAbundance.objects.all().delete()
                kegg_df = pd.read_csv(kegg_file, sep='\t')
                records = []
                for _, row in kegg_df.iterrows():
                    records.append(KeggAbundance(
                        l1=clean_str(row.get('L1')),
                        l2=clean_str(row.get('L2')),
                        l3=clean_str(row.get('L3')),
                        nasal=safe_float(row.get('nasal')),
                        css=safe_float(row.get('css')),
                        gut=safe_float(row.get('gut')),
                        suit=safe_float(row.get('suit')),
                        skin=safe_float(row.get('skin')),
                        iss_cell=safe_float(row.get('iss_cell')),
                        iss=safe_float(row.get('iss')),
                        oral=safe_float(row.get('oral'))
                    ))
                if records:
                    KeggAbundance.objects.bulk_create(records, batch_size=3000)
                self.stdout.write(f"Loaded {len(records)} global KEGG rows.")
            except Exception as e:
                self.stderr.write(f"Error loading global KEGG: {e}")

        # 6. 载入全局抗性大类数据 (Drug_Class.tsv)
        dc_file = os.path.join(base_path, 'Drug_Class.tsv')
        if os.path.exists(dc_file):
            self.stdout.write("Loading Drug Class resistance data from Drug_Class.tsv...")
            try:
                DrugClassAbundance.objects.all().delete()
                df = pd.read_csv(dc_file, sep='\t')
                class_col = df.columns[0]
                sources = df.columns[1:]
                records = []
                for _, row in df.iterrows():
                    dc_name = clean_str(row[class_col])
                    if not dc_name:
                        continue
                    for src in sources:
                        val = safe_float(row[src])
                        records.append(DrugClassAbundance(
                            drug_class=dc_name,
                            source=clean_str(src).upper(), # 统一转换为大写对齐
                            abundance=val
                        ))
                if records:
                    DrugClassAbundance.objects.bulk_create(records, batch_size=4000)
                self.stdout.write(f"Loaded {len(records)} Drug Class records.")
            except Exception as e:
                self.stderr.write(f"Error loading Drug Class: {e}")

        # 7. 载入全局耐药物理机制数据 (Resistance_Mechanism.tsv)
        rm_file = os.path.join(base_path, 'Resistance_Mechanism.tsv')
        if os.path.exists(rm_file):
            self.stdout.write("Loading Resistance Mechanism data from Resistance_Mechanism.tsv...")
            try:
                ResistanceMechanismAbundance.objects.all().delete()
                df = pd.read_csv(rm_file, sep='\t')
                mech_col = df.columns[0]
                sources = df.columns[1:]
                records = []
                for _, row in df.iterrows():
                    rm_name = clean_str(row[mech_col])
                    if not rm_name:
                        continue
                    for src in sources:
                        val = safe_float(row[src])
                        records.append(ResistanceMechanismAbundance(
                            mechanism=rm_name,
                            source=clean_str(src).upper(),
                            abundance=val
                        ))
                if records:
                    ResistanceMechanismAbundance.objects.bulk_create(records, batch_size=4000)
                self.stdout.write(f"Loaded {len(records)} Resistance Mechanism records.")
            except Exception as e:
                self.stderr.write(f"Error loading Resistance Mechanism: {e}")

        # (F) 蛋白 FoldX 突变稳定性表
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

    def load_gff_file(self, filepath, project):
        self.stdout.write(f"Parsing GFF annotations: {filepath}")
        gff_data = {}
        with open(filepath, 'r', encoding='utf-8') as f:
            for line in f:
                if line.startswith('#') or not line.strip():
                    continue
                parts = line.strip().split('\t')
                if len(parts) < 9:
                    continue
                
                contig = parts[0].strip()
                feature_type = parts[2].strip()
                
                if feature_type.lower() not in ('cds', 'rrna', 'trna', 'gene'):
                    continue
                    
                start = int(parts[3])
                end = int(parts[4])
                strand = parts[6].strip()
                
                attrs = {}
                for attr in parts[8].split(';'):
                    if '=' in attr:
                        k, v = attr.split('=', 1)
                        attrs[k.strip().lower()] = v.strip()
                
                gene_id = attrs.get('id', attrs.get('name', attrs.get('parent', '')))
                gene_id = gene_id.replace('"', '').replace("'", "").strip()
                
                if gene_id:
                    gff_data[gene_id] = {
                        'contig': contig,
                        'start': start,
                        'end': end,
                        'strand': strand,
                        'feature_type': feature_type
                    }
                    
        genes_in_db = {g.gene_id: g for g in Gene.objects.filter(project=project)}
        updated_genes = []
        for gid, info in gff_data.items():
            g = genes_in_db.get(gid)
            if g:
                g.contig = info['contig']
                g.start = info['start']
                g.end = info['end']
                g.strand = info['strand']
                g.feature_type = info['feature_type']
                updated_genes.append(g)
                
        if updated_genes:
            Gene.objects.bulk_update(updated_genes, ['contig', 'start', 'end', 'strand', 'feature_type'], batch_size=2000)
            self.stdout.write(f"Matched & updated {len(updated_genes)} GFF structural nodes.")

    def load_tsv_sample_variants(self, filepath, project):
        records = []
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

                records.append(SampleVariant(
                    sample=sample,
                    gene=gene,
                    contig=clean_str(r.get('contig')),
                    pos=safe_int(r.get('pos')),
                    ref=clean_str(r.get('ref')),
                    alt=clean_str(r.get('alt')),
                    ref_count=safe_int(r.get('ref_count') or r.get('ref_freq')),
                    alt_count=safe_int(r.get('alt_count') or r.get('alt_freq')),
                    dp=safe_int(r.get('dp') or r.get('depth')),
                    vaf=safe_float(r.get('vaf') or r.get('frequency')),
                    is_variant=clean_str(r.get('is_variant')).lower() == 'true'
                ))
        if records:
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
                    mutation_type=clean_str(r.get('mutation_type'), 'synonymous'),
                    strain_change_summary=clean_str(r.get('strain_change_summary') or r.get('strain_change'))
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

    def load_tsv_bracken(self, filepath, project):
        self.stdout.write(f"Parsing Bracken abundance profile: {filepath}")
        records = []
        sample_cache = {s.sample_id: s for s in Sample.objects.filter(project=project)}
        
        with open(filepath, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter='\t')
            for row in reader:
                r = {clean_str(k).lower(): v for k, v in row.items()}
                sample_id_val = clean_str(r.get('sample_id') or r.get('sample'))
                taxon_name = clean_str(r.get('name') or r.get('taxon') or r.get('taxonomy') or r.get('taxon_name'))
                taxon_level = clean_str(r.get('level') or r.get('taxonomy_level')).upper()
                abundance = safe_float(r.get('fraction') or r.get('abundance') or r.get('fraction_of_total_reads'))
                
                if not sample_id_val or not taxon_name or not taxon_level:
                    continue
                    
                sample = sample_cache.get(sample_id_val)
                if not sample:
                    continue
                
                records.append(TaxonAbundance(
                    project=project,
                    sample=sample,
                    taxon_name=taxon_name,
                    taxon_level=taxon_level,
                    abundance=abundance
                ))
                
        if records:
            TaxonAbundance.objects.filter(project=project).delete()
            TaxonAbundance.objects.bulk_create(records, batch_size=4000)
            self.stdout.write(f"Loaded {len(records)} taxonomic abundance entries.")