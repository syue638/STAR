# STAR/settings.py

import os
from pathlib import Path

# 1. 基础路径配置
BASE_DIR = Path(__file__).resolve().parent.parent

# 2. 安全与开发调试配置
SECRET_KEY = 'django-insecure-star-project-default-key-replace-this-in-production'

DEBUG = True

ALLOWED_HOSTS = ['*']  # 允许任何本地和外部主机访问，避免 Host 报错


# 3. 注册的应用程序列表
INSTALLED_APPS = [
'django.contrib.admin',
'django.contrib.auth',
'django.contrib.contenttypes',
'django.contrib.sessions',
'django.contrib.messages',
'django.contrib.staticfiles',
'core', 
]

# 4. 中间件配置
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# 5. 主路由和服务器运行配置
ROOT_URLCONF = 'STAR.urls'  # 👈 确保指向改名后的 STAR 目录

WSGI_APPLICATION = 'STAR.wsgi.application'  # 👈 确保指向改名后的 STAR 目录


# 6. 模板引擎配置
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        # 👈 让 Django 去项目根目录下的 templates/ 寻找 index.html 网页文件
        'DIRS': [os.path.join(BASE_DIR, 'templates')],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]


# 7. 数据库配置 (默认使用轻量级本地文件数据库 SQLite)
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}


# 8. 密码验证器（创建管理员账号时校验复杂度）
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# 9. 语言、时区及本地化配置
LANGUAGE_CODE = 'zh-hans'  # 简体中文界面

TIME_ZONE = 'Asia/Shanghai'  # 中国标准时间 (北京时间)

USE_I18N = True

USE_TZ = True


# 10. 静态资源（CSS、JS、Images）基础 URL
STATIC_URL = '/static/'

STATICFILES_DIRS = [
    BASE_DIR / 'static',
]


STATIC_ROOT = BASE_DIR / 'staticfiles'

# 11. 自增主键的字段类型默认配置
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'