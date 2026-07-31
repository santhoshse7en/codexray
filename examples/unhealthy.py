"""Example intentionally unhealthy module for demos."""

def process(data=[]):
    try:
        return eval(data)
    except:
        return None
