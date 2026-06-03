# core/views.py
import os
from django.conf import settings
from django.http import JsonResponse, Http404, FileResponse
from django.shortcuts import render, get_object_or_404
from django.db.models import Count, Q, Sum
from core.models import Project, Sample, Gene, SampleVariant, VariantSite, ProteinStability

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
    
    # 动态、深度且不区分大小写地判定当前数据源是否存在 Site / Host 字段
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

    # 时序采样批次聚合
    batches = samples_qs.values('collect_time')\
        .annotate(count=Count('sample_id'))\
        .order_by('collect_time')
    
    # 部位分布聚合
    sites_list = []
    if has_sites:
        sites_list = list(samples_qs.exclude(collect_site__isnull=True).exclude(collect_site='').exclude(collect_site__iexact='nan')\
            .values('collect_site')\
            .annotate(count=Count('sample_id'))\
            .order_by('-count'))
            
    # 受试者宿主分布聚合（合并 host 与 host_sex 联动查询）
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
    """支持全局数据库级检索和排序的基因列表 API"""
    q = request.GET.get('q', '')
    page = int(request.GET.get('page', 1))
    page_size = int(request.GET.get('page_size', 15))
    sort_col = request.GET.get('sort_col', 'gene_id').strip().lower()
    sort_dir = request.GET.get('sort_dir', 'asc').strip().lower()

    genes_qs = Gene.objects.filter(project_id=project_id)
    if q:
        genes_qs = genes_qs.filter(
            Q(gene_id__icontains=q) | 
            Q(description__icontains=q) | 
            Q(ko__icontains=q)
        )

    # 白名单匹配映射，防止 SQL 注入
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
    """整理出当前数据源下，有突变且有注释的基因的四级分类功能树结构"""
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
    """获取选定 KO 节点下的发生变异突变的基因列表"""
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
    })

def api_gene_variant_sites(request, gene_id):
    """支持全局数据库级检索和排序的变异位点 API"""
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
    
    # 按照排序列在数据库层执行全局查询与分页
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
        })

    return JsonResponse({
        'total': total_count,
        'page': page,
        'page_size': page_size,
        'results': data_list
    })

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