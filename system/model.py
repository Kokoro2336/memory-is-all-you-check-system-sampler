"""
model.py

时序内存泄漏预测模型训练和推理模块
基于dataproc.py的时序特征提取架构
"""
import os
import pickle
import logging
from config import *
from datetime import datetime
import time
import pickle
import os
import logging
from datetime import datetime

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'temporal_model.pkl')
ARTIFACTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'temporal_model_artifacts.pkl')
# 生成文件夹名（包含时间戳）
TIMESTAMP = datetime.now().strftime('%Y%m%d_%H%M%S')

# 加载和预测函数
def load_model(model_path=ARTIFACTS_PATH):
    """加载训练好的时序模型"""
    try:
        if not os.path.exists(model_path):
            print(f"模型文件不存在: {model_path}")
            return None
            
        with open(model_path, 'rb') as f:
            model_artifacts = pickle.load(f)
        
        print(f"成功加载模型: {model_path}")
        print(f"模型版本: {model_artifacts.get('model_version', 'unknown')}")
        print(f"训练样本数: {model_artifacts.get('training_samples_count', 'unknown')}")
        print(f"窗口大小: {model_artifacts.get('window_size', 'unknown')}")
        
        return model_artifacts
        
    except Exception as e:
        print(f"加载模型失败: {str(e)}")
        return None

def setup_logging(log_dir):
    """
    设置日志记录
    
    Args:
        log_dir: 日志文件目录
    """
    # 确保日志目录存在
    os.makedirs(log_dir, exist_ok=True)
    
    # 使用固定的日志文件名
    log_filename = os.path.join(log_dir, 'model_training.log')
    
    # 配置日志记录器
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8', mode='w'),  # 使用覆盖模式
        ],
        force=True  # 强制重新配置
    )
    
    return log_filename

def train_model(all_features, test_size=0.2, model_type='RandomForest', training_type='Classification'):
    """训练基于LSAN检测结果的监督学习模型
    
    Args:
        training_samples: prepare_lsan_supervised_training_data()生成的训练样本
        test_size: 测试集比例
        model_type: 'regression' 或 'classification'
    
    Returns:
        model_artifacts: 训练好的模型和相关信息
    """
    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (
        mean_squared_error, r2_score, mean_absolute_error,
    )

    # setup_logging(log_dir)  # 设置日志记录
    logging.info("开始训练模型...")
    
    if not all_features:
        logging.info("No training samples provided")
        return None

    # 构建特征矩阵和标签向量
    feature_vectors = []
    labels = []
    
    # 获取特征向量，和leak bytes标签
    for pid, epochs in all_features.items():
        for epoch_data in epochs.values():
            leak_bytes = epoch_data.get('leak_bytes', 0)

            # filter out sample with negative value
            if leak_bytes >= 0:
                # --- CRITICAL FIX: Build feature vector using the authoritative list ---
                # This guarantees the order is always correct and handles missing features gracefully.
                current_feature_vector = [epoch_data.get(feature_name, 0) for feature_name in ALL_FEATURE_NAMES]
                feature_vectors.append(current_feature_vector)

                if training_type == 'Regression':
                    # The label extraction can remain the same
                    labels.append(leak_bytes)
                elif training_type == 'Classification':
                    # transform the leak bytes into boolean
                    labels.append(leak_bytes > 0)
    
    if not feature_vectors:
        logging.info("No valid feature vectors extracted")
        return None
    
    # 转换为numpy数组
    X = np.array(feature_vectors)
    y = np.array(labels)
    
    logging.info(f"Feature matrix shape: {X.shape}")
    
    # 分割训练和测试集
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=42,
        stratify=y if training_type == 'Classification' else None  # stratify attr is not fit for regression tasks
    )
    
    # 特征标准化
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # 选择和训练模型
    if model_type == 'RandomForest':
        if training_type == 'Regression':
            model = RandomForestRegressor(n_estimators=100, random_state=42)
            model.fit(X_train_scaled, y_train)
            
            # 评估
            y_pred = model.predict(X_test_scaled)
            mse = mean_squared_error(y_test, y_pred)
            r2 = r2_score(y_test, y_pred)
            mae = mean_absolute_error(y_test, y_pred)
            
            logging.info(f"Regression Results:")
            logging.info(f"  MSE: {mse:.4f}")
            logging.info(f"  R²: {r2:.4f}")
            logging.info(f"  MAE: {mae:.4f}")
        
            evaluation_metrics = {'mse': mse, 'r2': r2, 'mae': mae}
        
        elif training_type == 'Classification':
            from sklearn.ensemble import RandomForestClassifier
            from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
            
            model = RandomForestClassifier(n_estimators=100, random_state=42)
            model.fit(X_train_scaled, y_train)
            
            # 评估
            y_pred = model.predict(X_test_scaled)
            accuracy = accuracy_score(y_test, y_pred)
            class_report = classification_report(y_test, y_pred)
            
            logging.info(f"RandomForest Classification Results:")
            logging.info(f"  Accuracy: {accuracy:.4f}")
            logging.info(f"  Classification Report:")
            logging.info(f"{class_report}")
            
            evaluation_metrics = {'accuracy': accuracy, 'classification_report': class_report}
        
    elif model_type == 'LightGBM':  
        if training_type == 'Regression':
            from lightgbm import LGBMRegressor
            
            model = LGBMRegressor(
                n_estimators=100,
                random_state=42,
                verbosity=-1  # suppress warnings
            )
            model.fit(X_train_scaled, y_train)

            # 评估
            y_pred = model.predict(X_test_scaled)
            mse = mean_squared_error(y_test, y_pred)
            r2 = r2_score(y_test, y_pred)
            mae = mean_absolute_error(y_test, y_pred)
            
            logging.info(f"LightGBM Regression Results:")
            logging.info(f"  MSE: {mse:.4f}")
            logging.info(f"  R²: {r2:.4f}")
            logging.info(f"  MAE: {mae:.4f}")
            
            evaluation_metrics = {'mse': mse, 'r2': r2, 'mae': mae}

        elif training_type == 'Classification':
            from lightgbm import LGBMClassifier
            from sklearn.metrics import accuracy_score, classification_report
            
            model = LGBMClassifier(
                n_estimators=100,
                random_state=42,
                verbosity=-1  # suppress warnings
            )
            model.fit(X_train_scaled, y_train)
            
            # 评估
            y_pred = model.predict(X_test_scaled)
            accuracy = accuracy_score(y_test, y_pred)
            class_report = classification_report(y_test, y_pred)

            logging.info(f"LightGBM Classification Results:")
            logging.info(f"  Accuracy: {accuracy:.4f}")
            logging.info(f"  Classification Report:")
            logging.info(f"{class_report}")
            
            evaluation_metrics = {'accuracy': accuracy, 'classification_report': class_report}
    
    # 特征重要性分析
    feature_importance = None
    
    if hasattr(model, 'feature_importances_'):
        feature_importance = dict(zip(ALL_FEATURE_NAMES, model.feature_importances_))
        top_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)[:15]
        
        logging.info(f"\nTop 15 Important Features:")
        for name, importance in top_features:
            logging.info(f"  {name}: {importance:.4f}")
        
        # 绘制特征重要性图表
        plot_feature_importance(feature_importance, model_type)
    
    # 构建模型artifacts
    model_artifacts = {
        'model': model,
        'scaler': scaler,
        'model_type': model_type,
        'feature_names': ALL_FEATURE_NAMES,
        'feature_importance': feature_importance if feature_importance else {},
        'evaluation_metrics': evaluation_metrics,
        'training_info': {
            'n_samples': X.shape[0],  # 修正：使用X.shape[0]而不是不存在的training_samples
            'n_features': X.shape[1],
            'n_train': len(X_train),
            'n_test': len(X_test),
            'label_stats': {
                'mean': float(np.mean(y)),
                'std': float(np.std(y)),
                'min': float(np.min(y)),
                'max': float(np.max(y))
            }
        },
        'training_timestamp': time.time(),
        'model_version': '2.0_enhanced_with_plots'
    }
    
    # 保存模型到文件
    save_model_artifacts(model_artifacts, model_type)
    
    return model_artifacts


def plot_feature_importance(feature_importance, model_type):
    """绘制并保存特征重要性图表"""
    import matplotlib.pyplot as plt
    import matplotlib
    matplotlib.use('Agg')  # 使用非交互式后端
    
    try:
        # 获取Top 15重要特征
        top_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)[:15]
        features, importances = zip(*top_features)
        
        # 创建图表
        plt.figure(figsize=(12, 8))
        bars = plt.barh(range(len(features)), importances, color='skyblue', alpha=0.8)
        
        # 设置标签和标题
        plt.yticks(range(len(features)), features)
        plt.xlabel('Feature Importance', fontsize=12)
        plt.title(f'Top 15 Feature Importance - {model_type} Model', fontsize=14, fontweight='bold')
        plt.gca().invert_yaxis()  # 重要性高的在上方
        
        # 在每个柱子上添加数值标签
        for i, (bar, importance) in enumerate(zip(bars, importances)):
            plt.text(bar.get_width() + 0.001, bar.get_y() + bar.get_height()/2, 
                    f'{importance:.4f}', ha='left', va='center', fontsize=9)
        
        # 调整布局
        plt.tight_layout()
        
        # 保存图表
        output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'origin', TIMESTAMP)
        os.makedirs(output_dir, exist_ok=True)
        
        plot_filename = os.path.join(output_dir, f'feature_importance_{model_type}_{TIMESTAMP}.png')
        
        plt.savefig(plot_filename, dpi=300, bbox_inches='tight')
        plt.close()  # 关闭图表释放内存
        
        logging.info(f"✅ 特征重要性图表已保存: {plot_filename}")
        
    except Exception as e:
        logging.info(f"⚠️ 绘制特征重要性图表失败: {str(e)}")


def save_model_artifacts(model_artifacts, model_type):
    """保存模型artifacts到文件"""
    try:
        
        # 创建模型保存目录（origin目录）
        model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'origin', TIMESTAMP)
        os.makedirs(model_dir, exist_ok=True)
        
        # 保存完整的model artifacts（包含所有信息）
        artifacts_filename = os.path.join(model_dir, f'model_artifacts_{model_type}_{TIMESTAMP}.pkl')
        with open(artifacts_filename, 'wb') as f:
            pickle.dump(model_artifacts, f)
        
        # 单独保存模型文件（便于快速加载）
        model_filename = os.path.join(model_dir, f'trained_model_{model_type}_{TIMESTAMP}.pkl')
        with open(model_filename, 'wb') as f:
            pickle.dump({
                'model': model_artifacts['model'],
                'scaler': model_artifacts['scaler'],
                'feature_names': model_artifacts['feature_names'],
                'model_type': model_artifacts['model_type']
            }, f)
        
        # 保存最新模型的符号链接（覆盖式）
        latest_artifacts = os.path.join(model_dir, f'latest_model_artifacts_{model_type}.pkl')
        latest_model = os.path.join(model_dir, f'latest_trained_model_{model_type}.pkl')
        
        # 在Windows上直接复制，在Unix系统上创建符号链接
        import shutil
        shutil.copy2(artifacts_filename, latest_artifacts)
        shutil.copy2(model_filename, latest_model)
        
        logging.info(f"✅ 模型已保存:")
        logging.info(f"   完整artifacts: {artifacts_filename}")
        logging.info(f"   模型文件: {model_filename}")
        logging.info(f"   最新版本: {latest_model}")
        
        # 保存训练日志
        log_filename = os.path.join(model_dir, f'training_log_{model_type}_{TIMESTAMP}.txt')
        with open(log_filename, 'w', encoding='utf-8') as f:
            f.write(f"模型训练日志 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write("="*50 + "\n")
            f.write(f"模型类型: {model_type}\n")
            f.write(f"训练样本数: {model_artifacts['training_info']['n_samples']}\n")
            f.write(f"特征维度: {model_artifacts['training_info']['n_features']}\n")
            f.write(f"训练集大小: {model_artifacts['training_info']['n_train']}\n")
            f.write(f"测试集大小: {model_artifacts['training_info']['n_test']}\n")
            f.write(f"标签统计: {model_artifacts['training_info']['label_stats']}\n")
            f.write(f"Testbench: {BEST_PARAMETERS.get('test_benches', [])}\n")
            f.write(f"窗口大小: {BEST_PARAMETERS.get('window_size', 'unknown')}\n")
            f.write("\n评估指标:\n")
            for metric, value in model_artifacts['evaluation_metrics'].items():
                if metric == 'classification_report':
                    f.write(f"\n{metric}:\n{value}\n")
                else:
                    f.write(f"  {metric}: {value:.4f}\n")
            
            if model_artifacts.get('feature_importance'):
                f.write("\nTop 10 重要特征:\n")
                top_features = sorted(model_artifacts['feature_importance'].items(), 
                                    key=lambda x: x[1], reverse=True)[:10]
                for name, importance in top_features:
                    f.write(f"  {name}: {importance:.4f}\n")
        
        logging.info(f"   训练日志: {log_filename}")

        # TODO: 根据R^2 score，对模型优劣进行评估，放入到model/selected不同的Tiers文件夹中
        
    except Exception as e:
        logging.info(f"⚠️ 保存模型失败: {str(e)}")
        import traceback
        traceback.print_exc()
