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

# 生成文件夹名（包含时间戳）
TIMESTAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
# selected文件夹路径
SELECTED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'selected')

def load_model(directory=SELECTED_DIR):
    t0_dir = os.path.join(directory, 'T0')
    t1_dir = os.path.join(directory, 'T1')
    t2_dir = os.path.join(directory, 'T2')

    if not os.path.exists(t0_dir):
        os.makedirs(t0_dir)
    if not os.path.exists(t1_dir):
        os.makedirs(t1_dir)
    if not os.path.exists(t2_dir):
        os.makedirs(t2_dir)

    try:
        for tier in os.listdir(directory):
            tier_path = os.path.join(directory, tier)
            if not os.path.isdir(tier_path):
                continue
            try:
                model_dirs = os.listdir(tier_path)
            except Exception:
                continue
            for model_dir in model_dirs:
                model_dir_path = os.path.join(tier_path, model_dir)
                if not os.path.isdir(model_dir_path):
                    continue
                model_artifacts_path = os.path.join(model_dir_path, 'model_artifacts.pkl')
                if os.path.exists(model_artifacts_path):
                    with open(model_artifacts_path, 'rb') as f:
                        model_artifacts = pickle.load(f)
                    logging.info(f"Selected model from {model_artifacts_path} with accuracy: {model_artifacts.get('training_info', {}).get('result', {}).get('accuracy', 'unknown')}")
                    print(f"成功加载模型: {model_artifacts_path}")
                    logging.info(f"模型版本: {model_artifacts.get('model_version', 'unknown')}")
                    logging.info(f"训练样本数: {model_artifacts.get('training_samples_count', 'unknown')}")
                    logging.info(f"窗口大小: {model_artifacts.get('window_size', 'unknown')}")
                    return model_artifacts
    except Exception as e:
        logging.error(f"加载模型失败: {str(e)}")
        print(f"加载模型失败: {str(e)}")
        return None
    logging.info("No suitable model found in selected directory.")
    print("No suitable model found in selected directory.")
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
            class_report = classification_report(y_test, y_pred, output_dict=True)

            logging.info(f"RandomForest Classification Results:")
            logging.info(f"  Accuracy: {accuracy:.4f}")
            logging.info(f"  Classification Report:")

            # Format the classification_report dict as a table
            headers = ["precision", "recall", "f1-score", "support"]
            # Get all class labels (excluding 'accuracy', 'macro avg', 'weighted avg')
            class_labels = [k for k in class_report.keys() if k not in ("accuracy", "macro avg", "weighted avg")]
            # Add macro avg and weighted avg at the end
            class_labels += [k for k in ("macro avg", "weighted avg") if k in class_report]

            # Header row
            header_row = f"{'':<12}" + ''.join([f"{h:<12}" for h in headers])
            logging.info(header_row)
            # Data rows
            for label in class_labels:
                row = class_report[label]
                row_str = f"{label:<12}"
                for h in headers:
                    val = row.get(h, "")
                    if isinstance(val, float):
                        row_str += f"{val:<12.4f}"
                    else:
                        row_str += f"{val:<12}"
                logging.info(row_str)
            # Accuracy row
            if "accuracy" in class_report:
                logging.info(f"{'accuracy':<12}{'':<36}{class_report['accuracy']:<12.4f}")

            # Add f1-score for true/false classes if available
            f1_true = class_report.get('True', {}).get('f1-score', None)
            f1_false = class_report.get('False', {}).get('f1-score', None)
            evaluation_metrics = {
                'accuracy': accuracy,
                'classification_report': class_report,
                'f1-score_true': f1_true,
                'f1-score_false': f1_false
            }
        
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
            class_report = classification_report(y_test, y_pred, output_dict=True)

            logging.info(f"LightGBM Classification Results:")
            logging.info(f"  Accuracy: {accuracy:.4f}")
            logging.info(f"  Classification Report:")

            # Format the classification_report dict as a table
            headers = ["precision", "recall", "f1-score", "support"]
            class_labels = [k for k in class_report.keys() if k not in ("accuracy", "macro avg", "weighted avg")]
            class_labels += [k for k in ("macro avg", "weighted avg") if k in class_report]
            header_row = f"{'':<12}" + ''.join([f"{h:<12}" for h in headers])
            logging.info(header_row)
            for label in class_labels:
                row = class_report[label]
                row_str = f"{label:<12}"
                for h in headers:
                    val = row.get(h, "")
                    if isinstance(val, float):
                        row_str += f"{val:<12.4f}"
                    else:
                        row_str += f"{val:<12}"
                logging.info(row_str)
            if "accuracy" in class_report:
                logging.info(f"{'accuracy':<12}{'':<36}{class_report['accuracy']:<12.4f}")

            f1_true = class_report.get('True', {}).get('f1-score', None)
            f1_false = class_report.get('False', {}).get('f1-score', None)
            evaluation_metrics = {
                'accuracy': accuracy,
                'classification_report': class_report,
                'f1-score_true': f1_true,
                'f1-score_false': f1_false
            }
    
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
            },
            'result': {
                'accuracy': float(accuracy) if training_type == 'Classification' else None,
                'f1-score_true': f1_true if training_type == 'Classification' else None,
                'f1-score_false': f1_false if training_type == 'Classification' else None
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

def evaluate_model_tier(model_artifacts, model_dir):
    """评估模型的Tier，并将其移动到对应的Tier目录"""
    f1_true = model_artifacts['training_info']['result'].get('f1-score_true', None)
    f1_false = model_artifacts['training_info']['result'].get('f1-score_false', None)

    t0_dir = os.path.join(SELECTED_DIR, 'T0')
    t1_dir = os.path.join(SELECTED_DIR, 'T1')
    t2_dir = os.path.join(SELECTED_DIR, 'T2')

    for d in [t0_dir, t1_dir, t2_dir]:
        if not os.path.exists(d):
            os.makedirs(d)

    # Only move if both f1_true and f1_false are not None and are numbers
    if isinstance(f1_true, (int, float)) and isinstance(f1_false, (int, float)):
        if f1_true >= 0.9 and f1_false >= 0.9:
            tier_dir = t0_dir
        elif (f1_true >= 0.9 and f1_false >= 0.85) or (f1_false >= 0.9 and f1_true >= 0.85):
            tier_dir = t1_dir
        elif f1_true >= 0.85 and f1_false >= 0.85:
            tier_dir = t2_dir
        else:
            tier_dir = None
        if tier_dir and os.path.exists(model_dir):
            import shutil
            shutil.move(model_dir, tier_dir)
            os.system(f"sudo chown -R $USER:$USER {os.path.join(tier_dir, os.path.basename(model_dir))}")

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
            f.write("\n评估指标 (表格):\n")
            # Print metrics as a table
            metrics = model_artifacts['evaluation_metrics']
            # Find max metric name length for alignment
            max_metric_len = max(len(str(m)) for m in metrics.keys()) if metrics else 10
            # Print all non-dict metrics as table rows
            for metric, value in metrics.items():
                if isinstance(value, dict):
                    continue
                if isinstance(value, float):
                    f.write(f"  {metric:<{max_metric_len}} : {value:.4f}\n")
                else:
                    f.write(f"  {metric:<{max_metric_len}} : {value}\n")
            # Print classification_report as a table if present
            if 'classification_report' in metrics and isinstance(metrics['classification_report'], dict):
                f.write(f"\nclassification_report (表格):\n")
                headers = ["precision", "recall", "f1-score", "support"]
                class_report = metrics['classification_report']
                class_labels = [k for k in class_report.keys() if k not in ("accuracy", "macro avg", "weighted avg")]
                class_labels += [k for k in ("macro avg", "weighted avg") if k in class_report]
                header_row = f"{'':<12}" + ''.join([f"{h:<12}" for h in headers])
                f.write(header_row + "\n")
                for label in class_labels:
                    row = class_report[label]
                    row_str = f"{label:<12}"
                    for h in headers:
                        val = row.get(h, "")
                        if isinstance(val, float):
                            row_str += f"{val:<12.4f}"
                        else:
                            row_str += f"{val:<12}"
                    f.write(row_str + "\n")
                if "accuracy" in class_report:
                    f.write(f"{'accuracy':<12}{'':<36}{class_report['accuracy']:<12.4f}\n")
            # Print f1-score_true and f1-score_false if present
            if 'f1-score_true' in metrics or 'f1-score_false' in metrics:
                f.write("\n")
                if 'f1-score_true' in metrics:
                    f.write(f"  {'f1-score_true':<{max_metric_len}} : {metrics['f1-score_true']:.4f}\n")
                if 'f1-score_false' in metrics:
                    f.write(f"  {'f1-score_false':<{max_metric_len}} : {metrics['f1-score_false']:.4f}\n")
            if model_artifacts.get('feature_importance'):
                f.write("\nTop 10 重要特征:\n")
                top_features = sorted(model_artifacts['feature_importance'].items(), 
                                    key=lambda x: x[1], reverse=True)[:10]
                for name, importance in top_features:
                    f.write(f"  {name}: {importance:.4f}\n")
        
        logging.info(f"   训练日志: {log_filename}")

        # 根据accuracy筛选出模型的Tier
        evaluate_model_tier(model_artifacts, model_dir)
        
    except Exception as e:
        logging.info(f"⚠️ 保存模型失败: {str(e)}")
        import traceback
        traceback.print_exc()
