# core/views.py
import os
import logging
from django.conf import settings
from django.http import JsonResponse, Http404, FileResponse
from django.shortcuts import render, get_object_or_404
from django.db.models import Count, Q, Sum, Min, Max, Avg
from core.models import (
    Project, Sample, Gene, SampleVariant, VariantSite, ProteinStability, 
    GlobalTaxonAbundance, KeggAbundance, DrugClassAbundance, ResistanceMechanismAbundance
)

logger = logging.getLogger(__name__)

def index(request):
    return render(request, 'index.html')

def api_global_stats(request):
    """首页顶层四大卡片计算"""
    total_projects = Project.objects.count()
    aggregate_data = Project.objects.aggregate(
        total_samples=Sum('samples_count'),
        total_genes=Sum('genes_count'),
        total_times=Sum('times_count')
    )
    return JsonResponse({
        'projects': total_projects,
        'samples': aggregate_data['total_samples'] or 0,
        'genes': aggregate_data['total_genes'] or 0,
        'times': aggregate_data['total_times'] or 0,
    })

def api_projects_list(request):
    projects = Project.objects.all()
    data = []
    for p in projects:
        data.append({
            'project_id': p.project_id,
            'name': p.project_id,
            'group': p.group,
            'description': p.description or '',
            'color': p.color,
            'icon': p.icon,
            'samples_count': p.samples_count,
            'genes_count': p.genes_count,
            'times_count': p.times_count,
        })
    return JsonResponse(data, safe=False)

def api_project_detail(request, project_id):
    project = get_object_or_404(Project, project_id=project_id)
    samples_qs = Sample.objects.filter(project=project)
    
    has_sites = samples_qs.exclude(collect_site__isnull=True)\
        .exclude(collect_site='')\
        .exclude(collect_site__iexact='nan')\
        .exclude(collect_site__iexact='none').exists()

    has_hosts = samples_qs.exclude(host__isnull=True)\
        .exclude(host='')\
        .exclude(host__iexact='nan')\
        .exclude(host__iexact='none').exists()

    has_sex = samples_qs.exclude(host_sex__isnull=True)\
        .exclude(host_sex='')\
        .exclude(host_sex__iexact='nan')\
        .exclude(host_sex__iexact='none').exists()

    batches = samples_qs.values('collect_time')\
        .annotate(count=Count('sample_id'))\
        .order_by('collect_time')
    
    sites_list = []
    if has_sites:
        sites_list = list(samples_qs.exclude(collect_site__isnull=True).exclude(collect_site='').exclude(collect_site__iexact='nan')\
            .values('collect_site')\
            .annotate(count=Count('sample_id'))\
            .order_by('-count'))
            
    hosts_list = []
    if has_hosts:
        hosts_list = list(samples_qs.exclude(host__isnull=True).exclude(host='').exclude(host__iexact='nan')\
            .values('host', 'host_sex')\
            .annotate(count=Count('sample_id'))\
            .order_by('-count'))

    return JsonResponse({
        'project_id': project.project_id,
        'group': project.group,
        'description': project.description or '',
        'color': project.color,
        'icon': project.icon,
        'total_samples': project.samples_count,
        'total_genes': project.genes_count,
        'total_times': project.times_count,
        'batches': list(batches),
        'has_sites': has_sites,
        'sites': sites_list,
        'has_hosts': has_hosts,
        'hosts': hosts_list,
        'has_sex': has_sex,
    })

def api_genes_list(request, project_id):
    """过滤：只展示具有活跃突变（variant_sites > 0）的基因列表 API"""
    q = request.GET.get('q', '')
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 15))
    sort_col = request.GET.get('sort_col', 'gene_id').strip().lower()
    sort_dir = request.GET.get('sort_dir', 'asc').strip().lower()

    genes_qs = Gene.objects.filter(project_id=project_id, variant_sites__gt=0)
    if q:
        genes_qs = genes_qs.filter(
            Q(gene_id__icontains=q) | 
            Q(description__icontains=q) | 
            Q(ko__icontains=q)
        )

    allowed_cols = {
        'gene_id': 'gene_id',
        'gene_length': 'gene_length',
        'callable_sites': 'callable_sites',
        'variant_sites': 'variant_sites',
        'mutation_density': 'mutation_density',
        'ko': 'ko',
        'l1': 'l1',
        'l2': 'l2',
        'description': 'description',
        'is_enzyme': 'is_enzyme'
    }

    db_col = allowed_cols.get(sort_col, 'gene_id')
    if sort_dir == 'desc':
        db_col = f"-{db_col}"

    total_count = genes_qs.count()
    start = (page - 1) * page_size
    end = start + page_size
    genes_data = genes_qs.order_by(db_col)[start:end]

    data_list = []
    for g in genes_data:
        data_list.append({
            'gene_id': g.gene_id,
            'gene_length': g.gene_length,
            'callable_sites': g.callable_sites,
            'variant_sites': g.variant_sites,
            'mutation_density': float(g.mutation_density),
            'KO': g.ko or '—',
            'L1': g.l1 or '—',
            'L2': g.l2 or '—',
            'description': g.description or '—',
            'is_enzyme': g.is_enzyme,
        })

    return JsonResponse({
        'total': total_count,
        'page': page,
        'page_size': page_size,
        'results': data_list
    })

def api_sample_variants(request, project_id):
    q = request.GET.get('q', '')
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 15))

    sv_qs = SampleVariant.objects.filter(sample__project_id=project_id)
    if q:
        sv_qs = sv_qs.filter(
            Q(sample__sample_id__icontains=q) | 
            Q(gene__gene_id__icontains=q) | 
            Q(contig__icontains=q)
        )

    total_count = sv_qs.count()
    start = (page - 1) * page_size
    end = start + page_size
    sv_data = sv_qs.select_related('sample', 'gene').order_by('sample_id', 'pos')[start:end]

    data_list = []
    for sv in sv_data:
        data_list.append({
            'sample': sv.sample.sample_id,
            'gene_id': sv.gene.gene_id,
            'contig': sv.contig,
            'pos': sv.pos,
            'ref': sv.ref,
            'alt': sv.alt,
            'ref_count': sv.ref_count,
            'alt_count': sv.alt_count,
            'DP': sv.dp,
            'VAF': float(sv.vaf),
            'is_variant': sv.is_variant,
            'collect_time': sv.sample.collect_time,
            'host': sv.sample.host or '—',
            'host_sex': sv.sample.host_sex or '—',
            'collect_site': sv.sample.collect_site,
        })

    return JsonResponse({
        'total': total_count,
        'page': page,
        'page_size': page_size,
        'results': data_list
    })

def api_project_functional_tree(request, project_id):
    genes_qs = Gene.objects.filter(project_id=project_id, variant_sites__gt=0)\
        .exclude(ko__isnull=True).exclude(ko='').exclude(ko='-')
    
    raw_data = list(genes_qs.values('l1', 'l2', 'l3', 'ko', 'description'))
    
    tree = {}
    for item in raw_data:
        l1 = item['l1'] or 'Unclassified'
        l2 = item['l2'] or 'Unclassified'
        l3 = item['l3'] or 'Unclassified'
        ko = item['ko'] or 'Unknown KO'
        desc = item['description'] or ''
        
        ko_desc = desc.replace(ko, '').strip() if ko in desc else desc
        ko_name = f"{ko} ({ko_desc[:65]}...)" if len(ko_desc) > 65 else f"{ko} ({ko_desc})" if ko_desc else ko
        
        if l1 not in tree:
            tree[l1] = {}
        if l2 not in tree[l1]:
            tree[l1][l2] = {}
        if l3 not in tree[l1][l2]:
            tree[l1][l2][l3] = {}
        if ko not in tree[l1][l2][l3]:
            tree[l1][l2][l3][ko] = {
                'ko_id': ko,
                'ko_name': ko_name,
                'gene_count': 0
            }
        tree[l1][l2][l3][ko]['gene_count'] += 1

    formatted_tree = []
    for l1_name, l2_dict in tree.items():
        l1_children = []
        for l2_name, l3_dict in l2_dict.items():
            l2_children = []
            for l3_name, ko_dict in l3_dict.items():
                l3_children = []
                for ko_id, ko_info in ko_dict.items():
                    l3_children.append({
                        'ko_id': ko_info['ko_id'],
                        'name': ko_info['ko_name'],
                        'count': ko_info['gene_count']
                    })
                l3_children.sort(key=lambda x: x['ko_id'])
                l2_children.append({
                    'name': l3_name,
                    'children': l3_children,
                    'count': sum(c['count'] for c in l3_children)
                })
            l2_children.sort(key=lambda x: x['name'])
            l1_children.append({
                'name': l2_name,
                'children': l2_children,
                'count': sum(c['count'] for c in l2_children)
            })
        l1_children.sort(key=lambda x: x['name'])
        formatted_tree.append({
            'name': l1_name,
            'children': l1_children,
            'count': sum(c['count'] for c in l1_children)
        })
    formatted_tree.sort(key=lambda x: x['name'])
    return JsonResponse(formatted_tree, safe=False)

def api_project_functional_genes(request, project_id, ko_id):
    genes_qs = Gene.objects.filter(project_id=project_id, ko=ko_id, variant_sites__gt=0).order_by('-variant_sites')
    data_list = []
    for g in genes_qs:
        data_list.append({
            'gene_id': g.gene_id,
            'gene_length': g.gene_length,
            'callable_sites': g.callable_sites,
            'variant_sites': g.variant_sites,
            'mutation_density': float(g.mutation_density),
            'KO': g.ko or '—',
            'L1': g.l1 or '—',
            'L2': g.l2 or '—',
            'L3': g.l3 or '—',
            'description': g.description or '—',
            'is_enzyme': g.is_enzyme,
        })
    return JsonResponse({'results': data_list}, safe=False)

def api_project_contigs_list(request, project_id):
    """获取突变位点最活跃的前 5 个 Contig 列表，供前端选择对比 (过滤 site_count <= 10 的碎片化 Contig)"""
    contigs = VariantSite.objects.filter(gene__project_id=project_id)\
        .values('contig')\
        .annotate(site_count=Count('id'))\
        .filter(site_count__gt=10)\
        .order_by('-site_count')
    return JsonResponse(list(contigs), safe=False)

def api_project_contig_landscape(request, project_id, contig_name):
    """获取特定 Contig 全景：合并人源与环境为单轨 Lollipop，并根据转换/颠换特征标记颜色 (高度防 None 型溃缩保护)"""
    try:
        sites_qs = VariantSite.objects.filter(gene__project_id=project_id, contig=contig_name)
        
        # 真实从 Gene 物理坐标表中提取 GFF 区间与链向
        genes_qs = Gene.objects.filter(project_id=project_id, contig=contig_name).exclude(start__isnull=True)
        genes_summary = []
        for g in genes_qs:
            genes_summary.append({
                'gene_id': g.gene_id,
                'start': g.start,
                'end': g.end,
                'strand': g.strand or '+',
                'feature_type': g.feature_type or 'CDS'
            })
        
        mutations = []
        for s in sites_qs:
            prop_val = float(s.prop_variant) if s.prop_variant is not None else 0.0
            mutations.append([
                s.pos, 
                prop_val, 
                s.gene_id, 
                s.mutation_type or 'synonymous',
                s.aa_change or 'synonymous'
            ])

        max_end_sites = sites_qs.aggregate(max_pos=Max('pos'))['max_pos'] or 0
        max_end_genes = genes_qs.aggregate(max_end=Max('end'))['max_end'] or 0
        max_pos = max(max_end_sites, max_end_genes) or 10000
        contig_length = max_pos + 100

        return JsonResponse({
            'contig_name': contig_name,
            'contig_length': contig_length,
            'mutations': mutations,
            'genes': genes_summary
        }, safe=False)
    except Exception as e:
        logger.error(f"api_project_contig_landscape failed: {str(e)}")
        return JsonResponse({'error': str(e)}, status=500)

def api_global_taxonomy(request):
    """
    首页物种分类丰度 API
    根据所选层级 (level: P, C, O, F, G, S)，汇总每个 source 下丰度最高的 Top 10 物种，其余全部归为 'Others'。
    """
    level = request.GET.get('level', 'P').strip().upper()
    
    # 提取所有可用的数据源
    sources_qs = GlobalTaxonAbundance.objects.filter(taxon_level=level).values_list('source', flat=True).distinct()
    sources_list = sorted(list(sources_qs))

    if not sources_list:
        return JsonResponse({'sources': [], 'taxa': [], 'series': []})

    # 1. 找出在该分类级别下，全局平均丰度最高的 Top 10 核心物种名称
    top_taxa_qs = GlobalTaxonAbundance.objects.filter(taxon_level=level)\
        .values('taxon_name')\
        .annotate(avg_ab=Avg('abundance'))\
        .order_by('-avg_ab')[:10]
    top_taxa_names = [t['taxon_name'] for t in top_taxa_qs]

    # 构建矩阵数据结构
    matrix = {taxon: [0.0] * len(sources_list) for taxon in top_taxa_names}
    others_values = [0.0] * len(sources_list)

    # 2. 依次计算每个 source 下的值
    for s_idx, src in enumerate(sources_list):
        items = GlobalTaxonAbundance.objects.filter(source=src, taxon_level=level)
        
        for item in items:
            name = item.taxon_name
            val = float(item.abundance)
            
            if name in matrix:
                matrix[name][s_idx] = val
        
        # 将 top 10 物种之外的剩余丰度累加进 Others
        sum_known = sum(matrix[t][s_idx] for t in top_taxa_names)
        others_val = max(0.0, 1.0 - sum_known)
        others_values[s_idx] = others_val

    # 3. 转换为 ECharts 格式的 series
    series_list = []
    for taxon_name in top_taxa_names:
        series_list.append({
            'name': taxon_name,
            'type': 'bar',
            'stack': 'total',
            'data': [round(v * 100, 3) for v in matrix[taxon_name]]
        })
    
    # 补充 Others
    series_list.append({
        'name': 'Others',
        'type': 'bar',
        'stack': 'total',
        'data': [round(v * 100, 3) for v in others_values]
    })

    return JsonResponse({
        'sources': [s.upper() for s in sources_list],
        'taxa': top_taxa_names + ['Others'],
        'series': series_list
    })

def api_global_kegg(request):
    """
    首页 KEGG 通路组成看板
    根据 L1/L2/L3 的选择进行数据聚合。
    """
    level = request.GET.get('level', 'L1').strip().upper()
    
    # 映射对应数据库字段
    group_field = 'l1'
    if level == 'L2':
        group_field = 'l2'
    elif level == 'L3':
        group_field = 'l3'

    sources_keys = ['nasal', 'css', 'gut', 'suit', 'skin', 'iss_cell', 'iss', 'oral']
    sources_labels = ['Nasal', 'CSS', 'Gut', 'Suit', 'Skin', 'ISS Cell', 'ISS', 'Oral']

    # 获取当前层级所有功能通路，去除 unclassified
    pathways_qs = KeggAbundance.objects.exclude(**{f"{group_field}__icontains": "unclassified"})\
        .exclude(**{f"{group_field}__isnull": True})\
        .exclude(**{group_field: ""})\
        .values(group_field)\
        .annotate(avg_val=Avg('css'))\
        .order_by(group_field)
    
    pathways = [p[group_field] for p in pathways_qs if p[group_field]]

    # 避免空值异常
    if not pathways:
        return JsonResponse({'sources': [], 'pathways': [], 'heatmap_data': [], 'source_makeup': {}})

    heatmap_data = []
    source_makeup = {label: [] for label in sources_labels}

    # 1. 逐个提取每一行功能分类的值
    for p_idx, p_name in enumerate(pathways):
        # 查找该通路下所有细分值的总丰度
        subset = KeggAbundance.objects.filter(**{group_field: p_name})
        
        sum_vals = {k: 0.0 for k in sources_keys}
        for sub in subset:
            for k in sources_keys:
                sum_vals[k] += getattr(sub, k, 0.0)

        # 填装矩阵值
        for s_idx, (k, label) in enumerate(zip(sources_keys, sources_labels)):
            val = round(sum_vals[k], 4)
            heatmap_data.append([s_idx, p_idx, val])
            
            # 单项目功能结构累加
            source_makeup[label].append({
                'name': p_name,
                'value': val
            })

    # 给单项目圆环图的数据进行丰度从高到低的排序
    for label in source_makeup:
        source_makeup[label] = sorted(source_makeup[label], key=lambda x: x['value'], reverse=True)

    return JsonResponse({
        'sources': sources_labels,
        'pathways': pathways,
        'heatmap_data': heatmap_data,
        'source_makeup': source_makeup
    })

def api_resistance_stats(request):
    """
    首页抗性基因看板 API
    根据所选数据源，分别加载该数据源下 Top 10 的抗性大类以及所有的机制分布相对丰度。
    """
    source = request.GET.get('source', '').strip().upper()
    
    # 提取库内所有可用的抗性数据源
    available_sources_dc = list(DrugClassAbundance.objects.values_list('source', flat=True).distinct())
    available_sources_rm = list(ResistanceMechanismAbundance.objects.values_list('source', flat=True).distinct())
    all_sources = sorted(list(set(available_sources_dc + available_sources_rm)))

    if not all_sources:
        return JsonResponse({'sources': [], 'selected_source': '', 'drug_class': [], 'radar': {}})

    # 若未指定，则默认选中第一个
    if not source or source not in all_sources:
        source = all_sources[0]

    # 1. 提取当前数据源中 Top 10 的 Drug Class
    dc_qs = DrugClassAbundance.objects.filter(source=source).order_by('-abundance')[:10]
    drug_class_data = []
    for item in dc_qs:
        drug_class_data.append({
            'name': item.drug_class,
            'value': float(item.abundance)
        })

    # 2. 提取该数据源下的耐药物理作用机制
    all_mechs_qs = ResistanceMechanismAbundance.objects.values('mechanism').annotate(max_val=Max('abundance'))
    
    indicator = []
    value_data = []
    
    for item in all_mechs_qs:
        mech_name = item['mechanism']
        max_v = float(item['max_val']) if item['max_val'] is not None else 1.0
        if max_v <= 0:
            max_v = 1.0
        
        # 耐药机制雷达图指标自适应封顶值
        indicator.append({
            'name': mech_name,
            'max': round(max_v * 1.1, 4)
        })
        
        # 读取当前源特定机制相对丰度
        src_val_qs = ResistanceMechanismAbundance.objects.filter(source=source, mechanism=mech_name).first()
        val = float(src_val_qs.abundance) if src_val_qs else 0.0
        value_data.append(round(val, 6))

    return JsonResponse({
        'sources': all_sources,
        'selected_source': source,
        'drug_class': drug_class_data,
        'radar': {
            'indicator': indicator,
            'series_data': value_data
        }
    })

def api_gene_detail(request, gene_id):
    g = get_object_or_404(Gene, gene_id=gene_id)
    return JsonResponse({
        'gene_id': g.gene_id,
        'description': g.description or '—',
        'ko': g.ko or '—',
        'gene_length': g.gene_length,
        'callable_sites': g.callable_sites,
        'variant_sites': g.variant_sites,
        'mutation_density': float(g.mutation_density),
        'l1': g.l1 or '—',
        'l2': g.l2 or '—',
        'l3': g.l3 or '—',
        'contig': g.contig or '—',
        'start': g.start or 0,
        'end': g.end or 0,
        'strand': g.strand or '—',
        'feature_type': g.feature_type or '—',
    })

def api_gene_contig_landscape(request, gene_id):
    """获取当前基因所在父本拼接片段（Contig）的 GFF 物理全景以及位点突变轨迹数据"""
    gene = get_object_or_404(Gene, gene_id=gene_id)
    contig_name = gene.contig
    
    if not contig_name or contig_name == '—':
        return JsonResponse({'error': 'No physical contig mapping found for this gene.'}, status=400)
        
    sites = VariantSite.objects.filter(gene__project_id=gene.project_id, contig=contig_name).order_by('pos')
    sites_list = []
    for s in sites:
        sites_list.append({
            'pos': s.pos,
            'prop_variant': float(s.prop_variant),
            'mutation_type': s.mutation_type,
            'aa_change': s.aa_change or 'synonymous'
        })
        
    features = Gene.objects.filter(project_id=gene.project_id, contig=contig_name).exclude(start__isnull=True).order_by('start')
    features_list = []
    for f in features:
        features_list.append({
            'gene_id': f.gene_id,
            'start': f.start,
            'end': f.end,
            'strand': f.strand or '+',
            'feature_type': f.feature_type or 'CDS',
            'ko': f.ko or '—',
            'l1': f.l1 or '—',
            'l2': f.l2 or '—',
            'l3': f.l3 or '—',
            'description': f.description or '—'
        })
        
    max_end = features.aggregate(max_end=Max('end'))['max_end'] or 10000
    contig_length = max_end + 300
    
    return JsonResponse({
        'gene_id': gene.gene_id,
        'contig_name': contig_name,
        'contig_length': contig_length,
        'sites': sites_list,
        'features': features_list
    })

def api_gene_variant_sites(request, gene_id):
    q = request.GET.get('q', '')
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 15))
    sort_col = request.GET.get('sort_col', 'pos').strip().lower()
    sort_dir = request.GET.get('sort_dir', 'asc').strip().lower()

    vs_qs = VariantSite.objects.filter(gene_id=gene_id)
    if q:
        vs_qs = vs_qs.filter(Q(pos__icontains=q) | Q(contig__icontains=q) | Q(site__icontains=q) | Q(aa_change__icontains=q))

    allowed_cols = {
        'pos': 'pos',
        'site': 'site',
        'contig': 'contig',
        'host': 'host',
        'feature_type': 'feature_type',
        'trajectory': 'trajectory',
        'base_allele': 'base_allele',
        'variant_alleles': 'variant_alleles',
        'n_observed': 'n_observed',
        'prop_variant': 'prop_variant',
        'max_variant_run': 'max_variant_run',
        'has_mixed_alleles': 'has_mixed_alleles',
        'accumulation_score': 'accumulation_score',
        'aa_change': 'aa_change',
        'mutation_type': 'mutation_type'
    }

    db_col = allowed_cols.get(sort_col, 'pos')
    if sort_dir == 'desc':
        db_col = f"-{db_col}"

    total_count = vs_qs.count()
    start = (page - 1) * page_size
    end = start + page_size
    vs_data = vs_qs.order_by(db_col)[start:end]

    data_list = []
    for s in vs_data:
        data_list.append({
            'pos': s.pos,
            'site': s.site,
            'contig': s.contig,
            'host': s.host or '—',
            'feature_type': s.feature_type,
            'trajectory': s.trajectory,
            'base_allele': s.base_allele,
            'variant_alleles': s.variant_alleles,
            'n_observed': s.n_observed,
            'prop_variant': float(s.prop_variant),
            'max_variant_run': s.max_variant_run,
            'has_mixed_alleles': s.has_mixed_alleles,
            'accumulation_score': float(s.accumulation_score),
            'aa_change': s.aa_change or '—',
            'mutation_type': s.mutation_type,
            'strain_change_summary': s.strain_change_summary or '—'
        })

    return JsonResponse({
        'total': total_count,
        'page': page,
        'page_size': page_size,
        'results': data_list
    })

def api_gene_all_trajectories(request, gene_id):
    """不分页返回该基因名下的所有突变位点，供轨迹图形全量精确绘制"""
    sites = VariantSite.objects.filter(gene_id=gene_id).order_by('pos')
    data_list = []
    for s in sites:
        data_list.append({
            'pos': s.pos,
            'site': s.site,
            'host': s.host or '—',
            'trajectory': s.trajectory,
            'mutation_type': s.mutation_type,
        })
    return JsonResponse(data_list, safe=False)

def api_gene_protein_view(request, gene_id):
    stabilities = ProteinStability.objects.filter(gene_id=gene_id).values(
        'mutation', 'mutation_type', 'ddg', 'stability_effect'
    )
    return JsonResponse(list(stabilities), safe=False)

def api_global_search(request):
    q = request.GET.get('q', '').strip()
    filter_type = request.GET.get('type', 'all')
    if not q:
        return JsonResponse([], safe=False)

    results = []
    if filter_type in ['all', 'source']:
        sources = Project.objects.filter(Q(description__icontains=q) | Q(project_id__icontains=q))[:5]
        for s in sources:
            results.append({
                'type': 'source', 'id': s.project_id, 'name': s.project_id, 'sub': s.group, 'icon': s.icon
            })

    if filter_type in ['all', 'gene']:
        genes = Gene.objects.filter(Q(gene_id__icontains=q) | Q(description__icontains=q))[:8]
        for g in genes:
            results.append({
                'type': 'gene', 'id': g.gene_id, 'name': g.gene_id, 'sub': g.description or '基因', 'icon': '🧬'
            })

    if filter_type in ['all', 'site']:
        sites = VariantSite.objects.filter(Q(pos__icontains=q) | Q(aa_change__icontains=q))[:5]
        for s in sites:
            results.append({
                'type': 'site', 'id': f"pos_{s.pos}", 'name': f"Position {s.pos}", 'sub': f"{s.gene_id} · {s.trajectory}", 'icon': '📍'
            })

    return JsonResponse(results, safe=False)

def download_pdb_file(request, gene_id):
    file_path = os.path.join(settings.BASE_DIR, 'data', 'raw', f"protein_{gene_id}.pdb")
    if os.path.exists(file_path):
        return FileResponse(open(file_path, 'rb'), content_type='application/octet-stream')
    raise Http404("PDB structure file not found.")