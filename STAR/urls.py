from django.urls import path
from core import views

urlpatterns = [
    path('', views.index, name='index'),
    
    # Rest API
    path('api/stats/', views.api_global_stats, name='api_global_stats'),
    path('api/projects/', views.api_projects_list, name='api_projects_list'),
    path('api/projects/<str:project_id>/', views.api_project_detail, name='api_project_detail'),
    path('api/projects/<str:project_id>/genes/', views.api_genes_list, name='api_genes_list'),
    path('api/projects/<str:project_id>/sample-variants/', views.api_sample_variants, name='api_sample_variants'),
    
    path('api/projects/<str:project_id>/functional-tree/', views.api_project_functional_tree, name='api_project_functional_tree'),
    path('api/projects/<str:project_id>/functional-genes/<str:ko_id>/', views.api_project_functional_genes, name='api_project_functional_genes'),
    
    # 首页全局物种丰度与功能通路聚合 API 映射
    path('api/global-taxonomy/', views.api_global_taxonomy, name='api_global_taxonomy'),
    path('api/global-kegg/', views.api_global_kegg, name='api_global_kegg'),
    
    # 数据源详情页的 Contigs 列表及全景比对
    path('api/projects/<str:project_id>/contigs-list/', views.api_project_contigs_list, name='api_project_contigs_list'),
    path('api/projects/<str:project_id>/contig-landscape/<str:contig_name>/', views.api_project_contig_landscape, name='api_project_contig_landscape'),
    
    path('api/genes/<str:gene_id>/', views.api_gene_detail, name='api_gene_detail'),
    path('api/genes/<str:gene_id>/contig-landscape/', views.api_gene_contig_landscape, name='api_gene_contig_landscape'),
    path('api/genes/<str:gene_id>/variant-sites/', views.api_gene_variant_sites, name='api_gene_variant_sites'),
    path('api/genes/<str:gene_id>/all-trajectories/', views.api_gene_all_trajectories, name='api_gene_all_trajectories'),
    path('api/genes/<str:gene_id>/protein/', views.api_gene_protein_view, name='api_gene_protein_view'),
    
    path('api/search/', views.api_global_search, name='api_global_search'),
    path('api/resistance-stats/', views.api_resistance_stats, name='api_resistance_stats'),
    path('download/pdb/<str:gene_id>/', views.download_pdb_file, name='download_pdb_file'),
]