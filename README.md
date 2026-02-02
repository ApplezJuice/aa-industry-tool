# Industry Tool Plugin for Alliance Auth

This is an industry tool plugin for [Alliance Auth](https://gitlab.com/allianceauth/allianceauth) (AA).

![License](https://img.shields.io/badge/license-GPLv3-green)
![python](https://img.shields.io/badge/python-3.10-informational)
![django](https://img.shields.io/badge/django-4.2-informational)

## Features

- Provides industry-related tools and utilities
- Integrates seamlessly with Alliance Auth
- Includes a sidebar menu item
- Customizable permissions system

## Installation

### For Development

1. Navigate to your AA development directory:
```bash
cd /path/to/aa-dev/working
```

2. Clone or locate the industry-tool repository:
```bash
git clone <repository-url> industry-tool
cd industry-tool
```

3. Install in editable mode:
```bash
pip install -e .
```

4. Add `industry_tool` to `INSTALLED_APPS` in your local.py settings:
```python
INSTALLED_APPS += [
    "industry_tool",
]
```

5. Run migrations:
```bash
python manage.py migrate
```

6. Restart your AA development server

### For Production

1. Install the package:
```bash
pip install aa-industry-tool
```

2. Add `industry_tool` to `INSTALLED_APPS` in your production settings

3. Run migrations:
```bash
python manage.py migrate
```

4. Restart your AA server

## Permissions

The plugin requires the following permission to access:
- `industry_tool.basic_access` - Basic access to the Industry Tool app

## Support

For issues, feature requests, or contributions, please refer to the project repository.
