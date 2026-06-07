# core/models.py
from django.db import models

class Project(models.Model):
    """数据源"""
    project_id = models.CharField(max_length=50, primary_key=True)  # 例如: CSS, SKIN
    group = models.CharField(max_length=100)                        # 类别，如 environment
    description = models.TextField(blank=True, null=True)           # 描述
    samples_count = models.IntegerField(default=0)                  # 样本数
    genes_count = models.IntegerField(default=0)                    # 基因数
    times_count = models.IntegerField(default=0)                    # 时间点数
    color = models.CharField(max_length=20, default='#3b82f6')
    icon = models.CharField(max_length=10, default='🛸')

    def save(self, *args, **kwargs):
        group_lower = str(self.group or '').lower()
        if 'env' in group_lower:
            self.color, self.icon = '#06b6d4', '🛸'
        elif 'skin' in group_lower or 'suit' in group_lower:
            self.color, self.icon = '#f59e0b', '🧑‍🚀'
        elif 'oral' in group_lower:
            self.color, self.icon = '#ec4899', '👄'
        elif 'nasal' in group_lower or 'naso' in group_lower:
            self.color, self.icon = '#8b5cf6', '👃'
        elif 'gut' in group_lower:
            self.color, self.icon = '#10b981', '🦠'
        super().save(*args, **kwargs)

    def __str__(self):
        return self.project_id

class Sample(models.Model):
    """样本明细"""
    sample_id = models.CharField(max_length=100, primary_key=True)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='samples')
    collect_time = models.CharField(max_length=50)                  # 例如: FD2
    time_rank = models.CharField(max_length=50)                     # 例如: t4
    host = models.CharField(max_length=100, blank=True, null=True)  # 例如: C001
    host_sex = models.CharField(max_length=10, blank=True, null=True)
    collect_site = models.CharField(max_length=100)

    def __str__(self):
        return self.sample_id

class Gene(models.Model):
    """基因概览"""
    gene_id = models.CharField(max_length=100, primary_key=True)
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='genes')
    gene_length = models.IntegerField()
    callable_sites = models.IntegerField()
    variant_sites = models.IntegerField(default=0)
    mutation_density = models.DecimalField(max_digits=8, decimal_places=3, default=0.0)
    ko = models.CharField(max_length=50, blank=True, null=True)
    l1 = models.CharField(max_length=100, blank=True, null=True)
    l2 = models.CharField(max_length=100, blank=True, null=True)
    l3 = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    enzymes = models.CharField(max_length=100, blank=True, null=True)
    is_enzyme = models.BooleanField(default=False)

    # GFF 基因物理坐标区段
    contig = models.CharField(max_length=100, blank=True, null=True)
    start = models.IntegerField(blank=True, null=True)
    end = models.IntegerField(blank=True, null=True)
    strand = models.CharField(max_length=5, blank=True, null=True)       # '+' 正向链， '-' 反向链
    feature_type = models.CharField(max_length=50, default='CDS')        # 'CDS', 'rRNA' 等

    def __str__(self):
        return self.gene_id

class SampleVariant(models.Model):
    """横截面样本突变记录"""
    sample = models.ForeignKey(Sample, on_delete=models.CASCADE, related_name='variants')
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='sample_variants')
    contig = models.CharField(max_length=100)
    pos = models.IntegerField()
    ref = models.CharField(max_length=10)
    alt = models.CharField(max_length=10)
    ref_count = models.IntegerField()
    alt_count = models.IntegerField()
    dp = models.IntegerField()
    vaf = models.DecimalField(max_digits=6, decimal_places=3)
    is_variant = models.BooleanField(default=False)

    class Meta:
        indexes = [
            models.Index(fields=['gene', 'pos']),
        ]

class VariantSite(models.Model):
    """时序突变轨迹特征"""
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='variant_sites_details')
    pos = models.IntegerField()
    site = models.CharField(max_length=100, default='Unknown')
    contig = models.CharField(max_length=100)
    host = models.CharField(max_length=100, blank=True, null=True)
    feature_type = models.CharField(max_length=50)
    trajectory = models.CharField(max_length=50)
    base_allele = models.CharField(max_length=10)
    variant_alleles = models.CharField(max_length=10)
    n_observed = models.IntegerField()
    prop_variant = models.DecimalField(max_digits=6, decimal_places=3)
    max_variant_run = models.IntegerField()
    has_mixed_alleles = models.BooleanField(default=False)
    accumulation_score = models.DecimalField(max_digits=6, decimal_places=2)
    aa_change = models.CharField(max_length=50, blank=True, null=True)
    mutation_type = models.CharField(max_length=50)
    strain_change_summary = models.CharField(max_length=100, blank=True, null=True)

    class Meta:
        unique_together = ('gene', 'pos', 'site', 'host')

class ProteinStability(models.Model):
    """FoldX 蛋白质突变稳定性效应"""
    gene = models.ForeignKey(Gene, on_delete=models.CASCADE, related_name='stabilities')
    mutation = models.CharField(max_length=50)
    mutation_type = models.CharField(max_length=100)
    ddg = models.DecimalField(max_digits=6, decimal_places=2)
    stability_effect = models.CharField(max_length=50)

class TaxonAbundance(models.Model):
    """Bracken 样本相对丰度谱数据模型"""
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='taxa_abundances')
    sample = models.ForeignKey(Sample, on_delete=models.CASCADE, related_name='taxa_abundances')
    taxon_name = models.CharField(max_length=200)                     # 分类群名称
    taxon_level = models.CharField(max_length=5)                       # 层级: 'P' (Phylum), 'G' (Genus), 'S' (Species)
    abundance = models.DecimalField(max_digits=8, decimal_places=6)     # 相对丰度占比 (0.0 到 1.0)

    def __str__(self):
        return f"{self.sample_id} - {self.taxon_name} ({self.abundance})"

class GlobalTaxonAbundance(models.Model):
    """跨项目整合的全局物种丰度数据模型（对应 taxonomy_abundance.tsv）"""
    source = models.CharField(max_length=50, db_index=True)           # 例如: CSS, nasal, gut...
    taxon_level = models.CharField(max_length=5, db_index=True)       # P, C, O, F, G, S
    taxon_name = models.CharField(max_length=200)
    abundance = models.FloatField()

    def __str__(self):
        return f"{self.source} [{self.taxon_level}] {self.taxon_name}: {self.abundance}"

class KeggAbundance(models.Model):
    """跨项目整合的全局功能相对丰度模型（对应 kegg_abundance.tsv）"""
    l1 = models.CharField(max_length=200, db_index=True)
    l2 = models.CharField(max_length=200, db_index=True)
    l3 = models.CharField(max_length=200, db_index=True)
    nasal = models.FloatField(default=0.0)
    css = models.FloatField(default=0.0)
    gut = models.FloatField(default=0.0)
    suit = models.FloatField(default=0.0)
    skin = models.FloatField(default=0.0)
    iss_cell = models.FloatField(default=0.0)
    iss = models.FloatField(default=0.0)
    oral = models.FloatField(default=0.0)

    def __str__(self):
        return f"{self.l3} (CSS={self.css})"

class DrugClassAbundance(models.Model):
    """抗性大类丰度模型 (对应 Drug_Class.tsv)"""
    drug_class = models.CharField(max_length=200)
    source = models.CharField(max_length=50, db_index=True)       # NASAL, ORAL, SKIN...
    abundance = models.FloatField()

    def __str__(self):
        return f"{self.source} - {self.drug_class}: {self.abundance}"

class ResistanceMechanismAbundance(models.Model):
    """耐药机制丰度模型 (对应 Resistance_Mechanism.tsv)"""
    mechanism = models.CharField(max_length=200)
    source = models.CharField(max_length=50, db_index=True)       # NASAL, ORAL, SKIN...
    abundance = models.FloatField()

    def __str__(self):
        return f"{self.source} - {self.mechanism}: {self.abundance}"