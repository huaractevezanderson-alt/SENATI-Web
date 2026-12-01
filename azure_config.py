from urllib.parse import urlsplit

def endpoint_v1(valor):
    """Acepta endpoint raíz de Azure o endpoint /openai/v1/."""
    p = urlsplit(valor.strip())
    if p.scheme != 'https' or not p.hostname or p.username or p.password or p.query or p.fragment or p.port not in (None,443):
        raise ValueError('Endpoint HTTPS de Azure inválido')
    if not p.hostname.endswith(('.openai.azure.com','.services.ai.azure.com','.cognitiveservices.azure.com')):
        raise ValueError('Dominio de Azure no válido')
    if p.path.rstrip('/') not in ('','/openai','/openai/v1'):
        raise ValueError('Usa el endpoint raíz o /openai/v1/')
    return f'https://{p.hostname}/openai/v1/'
