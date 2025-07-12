
"""
Machine Learning Memory Analyzer

analyze memory problem based on machine learning.
"""

def extract_features(alloc_event):
    features = {}
    
    features['pid'] = alloc_event.pid
    features['size'] = alloc_event.size
    features['alloc_type'] = alloc_event.alloc_type
    features['timestamp'] = alloc_event.timestamp
    features['addr'] = alloc_event.addr
    features['prev_ptr'] = alloc_event.prev_ptr
    
    return features

