# urls.py
from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    
    # Rest API
    path('api/stats/', views.api_global_stats, name='api_global_stats'),
    path('api/projects/', views.api_projects_list, name='api_projects_list'),
    path('api/projects/<str:project_id>/', views.api_project_detail, name='api_project_detail'),
    path('api/projects/<str:project_id>/genes/', views.api_genes_list, name='api_genes_list'),
    path('api/projects/<str:project_id>/sample-variants/', views.api_sample_variants, name='api_sample_variants'),
    
    # ===== 新增：用于功能分布四级树状目录与对应基因列表的 API 路由 =====
    path('api/projects/<str:project_id>/functional-tree/', views.api_project_functional_tree, name='api_project_functional_tree'),
    path('api/projects/<str:project_id>/functional-genes/<str:ko_id>/', views.api_project_functional_genes, name='api_project_functional_genes'),
    # =================================================================
    
    path('api/genes/<str:gene_id>/', views.api_gene_detail, name='api_gene_detail'),
    path('api/genes/<str:gene_id>/variant-sites/', views.api_gene_variant_sites, name='api_gene_variant_sites'),
    path('api/genes/<str:gene_id>/protein/', views.api_gene_protein_view, name='api_gene_protein_view'),
    
    path('api/search/', views.api_global_search, name='api_global_search'),
    path('download/pdb/<str:gene_id>/', views.download_pdb_file, name='download_pdb_file'),
]