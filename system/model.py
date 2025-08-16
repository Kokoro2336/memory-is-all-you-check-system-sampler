"""
model.py

时序内存泄漏预测模型训练和推理模块
基于dataproc.py的时序特征提取架构
"""
import os
import json
import pickle
import logging
from config import *
from datetime import datetime
import time
import pickle
import os
import logging

# 生成文件夹名（包含时间戳）
TIMESTAMP = datetime.now().strftime('%Y%m%d_%H%M%S')
# selected文件夹路径
SELECTED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'selected')
# best文件夹路径
BEST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'best')

def load_model(directory=BEST_DIR):
    if not BEST_DIR:
        os.makedirs(BEST_DIR)

    try:
        model_dirs = os.listdir(BEST_DIR)
        if not model_dirs:
            raise FileNotFoundError("No model directories found in the best directory.")

        model_dir = sorted(model_dirs)[-1]  # 选择最新的目录
        model_dir_path = os.path.join(BEST_DIR, model_dir)
        if not os.path.isdir(model_dir_path):
            raise NotADirectoryError(f"{model_dir_path} is not a directory.")

        model_artifacts_path = os.path.join(model_dir_path, 'model_artifacts.pkl')
        if os.path.exists(model_artifacts_path):
            with open(model_artifacts_path, 'rb') as f:
                model_artifacts = pickle.load(f)
            logging.info(f"Selected model from {model_artifacts_path} with accuracy: {model_artifacts.get('training_info', {}).get('result', {}).get('accuracy', 'unknown')}")
            print(f"成功加载模型: {model_artifacts_path}")
            logging.info(f"模型版本: {model_artifacts.get('model_version', 'unknown')}")
            logging.info(f"训练样本数: {model_artifacts.get('training_samples_count', 'unknown')}")
            logging.info(f"窗口大小: {model_artifacts.get('window_size', 'unknown')}")
            return model_artifacts['model'], model_artifacts['scaler']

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

def draw_mem_graphs(X, check_results, y, model, scaler):
    """
    Draw memory usage graphs based on the metrics and save them to the specified directory.
    This function should be implemented to process the memory usage data and generate a summary.
    """
    try:
        # perform prediction
        X_scaled = scaler.transform(X)
        predictions = model.predict(X_scaled)

        print("Drawing memory usage graphs...")
        # 创建模型保存目录（origin目录）
        model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'origin', TIMESTAMP)
        os.makedirs(model_dir, exist_ok=True)

        cumulative_data = [] # (epoch, cumulative_leak)
        cumulative_mem = 0
        for i in range(len(X)):
            cumulative_mem += y[i]  # 累计net_memory
            cumulative_data.append((i, cumulative_mem, predictions[i], check_results[i]))

        # print the cumulative data
        print("Cumulative data:")
        for epoch, leak, leak_bool, check_results in cumulative_data:
            print(f"Epoch: {epoch}, Cumulative Leak Bytes: {leak}, leak_bool: {leak_bool}, lsan_check_result: {check_results}")

        # start drawing graphs
        import matplotlib.pyplot as plt
        import numpy as np
        # Unpack x and y from cumulative_data
        x = [item[0] for item in cumulative_data]
        y = [item[1] for item in cumulative_data]
        leak_bools = [item[2] for item in cumulative_data]
        lsan_results = [item[3] for item in cumulative_data]
        plt.style.use('dark_background')
        plt.figure(figsize=(12, 7))
        # Find points where cumulative_leak_bytes increments
        red_points_x = []
        red_points_y = []
        for i in range(1, len(y)):
            if lsan_results[i] > 0:
                red_points_x.append(x[i])
                red_points_y.append(y[i])
        # Plot main line and all points
        plt.plot(x, y, color='cyan', linewidth=2)
        plt.scatter(x, y, color='cyan', s=60, zorder=3)  # Enlarge all dots
        # Mark increment points as red
        if red_points_x:
            plt.scatter(red_points_x, red_points_y, color='red', s=120, zorder=4, label='LSAN Detected Leak!')

        # Draw representative lines for legend
        plt.axvline(x=x[0], color='red', linestyle='--', alpha=0.5, linewidth=2, label='Leak (Model Prediction)')
        plt.axvline(x=x[0], color='blue', linestyle='--', alpha=0.5, linewidth=2, label='No Leak (Model Prediction)')

        # Draw all vertical lines without labels
        for i, leak_status in enumerate(leak_bools):
            color = 'red' if leak_status else 'blue'
            plt.axvline(x=x[i], color=color, linestyle='--', alpha=0.5, linewidth=2)

        plt.xlabel('epoch')
        plt.ylabel('mem not free')
        plt.title('Cumulative Memory Leak Over Epochs')
        plt.grid(True, linestyle='--', alpha=0.5)
        plt.legend()
        plt.tight_layout()
        graph_path = os.path.join(model_dir, f'prediction_actual_leak_comp.png')
        plt.savefig(graph_path)
        plt.close()
        logging.info(f"Memory usage graph saved to: {graph_path}")
        print(f"Memory usage graph saved to: {graph_path}")
    
    except Exception as e:
        logging.exception(f"Error drawing memory usage graphs: {str(e)}")
        print(f"Error drawing memory usage graphs: {str(e)}")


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
        sorted_keys = sorted(epochs.keys())
        for key in sorted_keys:
            epoch_data = epochs[key]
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

    # 为绘图分割出前30个样本
    if len(X) > 30:
        X_for_plot = X[:30]
    else:
        X_for_plot = X[:]

    net_memories = []
    lsan_leak_bytes = []
    try:
        from dataproc import junior_features
        count = 0
        for pid, process_junior_features in junior_features.items():
            sorted_keys = sorted(process_junior_features.keys())
            for key in sorted_keys:
                if count > 30:
                    break
                epoch_data = process_junior_features[key]
                net_memory = epoch_data.get('size_alloc', 0) - epoch_data.get('size_free', 0)
                net_memories.append(net_memory)
                count += 1

        count = 0
        for pid, process_features in all_features.items():
            sorted_keys = sorted(process_features.keys())
            for key in sorted_keys:
                if count > 30:
                    break
                epoch_data = process_features[key]
                lsan_leak_bytes.append(epoch_data.get('leak_bytes', 0))
                count += 1

    except Exception as e:
        logging.error(f"Error extracting net memories: {str(e)}")
    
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
    if model_type == 'LightGBM':  
        if training_type == 'Classification':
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
            # 单独保存预测效果图
            draw_mem_graphs(X_for_plot, lsan_leak_bytes, net_memories, model, scaler)

    # 将模型评估结果存储到log/trainntest.log
    if TRAINNTEST_DUMP:
        trainntest_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log', 'trainntest.log')
        if not os.path.exists(trainntest_path):
            os.makedirs(os.path.dirname(trainntest_path), exist_ok=True)
                
        with open(trainntest_path, 'a', encoding='utf-8') as f:
            dump_message = {
                'model_type': model_type,
                'training_type': training_type,
                **BEST_PARAMETERS,
                'random_free_n_factor': RANDOM_FREE_N_FACTOR,
                'classification_report': class_report if training_type == 'Classification' else None,
            }
            f.write(json.dumps(dump_message) + '\n')
    
    # 特征重要性分析
    feature_importance = None
    
    if hasattr(model, 'feature_importances_'):
        feature_importance = dict(zip(ALL_FEATURE_NAMES, model.feature_importances_))
        all_features_sorted = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)
        logging.info(f"\nAll Feature Importances:")
        for name, importance in all_features_sorted:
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
                'f1-score_false': f1_false if training_type == 'Classification' else None,
                'classification_report': class_report if training_type == 'Classification' else None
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
        # 获取全部16个特征
        all_features_sorted = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)
        features, importances = zip(*all_features_sorted)

        # 创建图表
        plt.figure(figsize=(10, 8))
        bars = plt.barh(range(len(features)), importances, color='skyblue', alpha=0.8)

        # 设置标签和标题
        plt.yticks(range(len(features)), features)
        plt.xlabel('Feature Importance', fontsize=12)
        plt.title(f'All Feature Importance - {model_type} Model', fontsize=14, fontweight='bold')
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
        if f1_true >= 0.92 and f1_false >= 0.92:
            tier_dir = t0_dir
        elif (f1_true >= 0.92 and f1_false >= 0.85) or (f1_false >= 0.92 and f1_true >= 0.85):
            tier_dir = t1_dir
        elif f1_true >= 0.85 and f1_false >= 0.85:
            tier_dir = t2_dir
        else:
            tier_dir = None

        if tier_dir and os.path.exists(model_dir):
            import shutil
            shutil.move(model_dir, tier_dir)
            os.system(f"sudo chown -R Kokoro2336:Kokoro2336 {os.path.join(tier_dir, os.path.basename(model_dir))}")

def save_model_artifacts(model_artifacts, model_type):
    """保存模型artifacts到文件"""
    try:
        
        # 创建模型保存目录（origin目录）
        model_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'origin', TIMESTAMP)
        os.makedirs(model_dir, exist_ok=True)
        
        # 保存完整的model artifacts（包含所有信息）
        artifacts_filename = os.path.join(model_dir, f'model_artifacts.pkl')
        with open(artifacts_filename, 'wb') as f:
            pickle.dump(model_artifacts, f)
        
        # 单独保存模型文件（便于快速加载）
        model_filename = os.path.join(model_dir, f'trained_model.pkl')
        with open(model_filename, 'wb') as f:
            pickle.dump({
                'model': model_artifacts['model'],
                'scaler': model_artifacts['scaler'],
                'feature_names': model_artifacts['feature_names'],
                'model_type': model_artifacts['model_type']
            }, f)

        logging.info(f"✅ 模型已保存:")
        logging.info(f"   完整artifacts: {artifacts_filename}")
        logging.info(f"   模型文件: {model_filename}")
        
        # 保存训练日志和评估指标到两个文件
        log_filename = os.path.join(model_dir, f'training_log_{model_type}_{TIMESTAMP}.txt')
        trainntest_log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'log', 'trainntest.log')
        def write_metrics_tables(file_handle):
            from config import BEST_PARAMETERS, WINDOW_SIZE, RANDOM_FREE_N_FACTOR
            file_handle.write(f"模型训练日志 - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            file_handle.write("="*50 + "\n")
            file_handle.write(f"模型类型: {model_type}\n")
            file_handle.write(f"训练样本数: {model_artifacts['training_info']['n_samples']}\n")
            file_handle.write(f"特征维度: {model_artifacts['training_info']['n_features']}\n")
            file_handle.write(f"训练集大小: {model_artifacts['training_info']['n_train']}\n")
            file_handle.write(f"测试集大小: {model_artifacts['training_info']['n_test']}\n")
            file_handle.write(f"标签统计: {model_artifacts['training_info']['label_stats']}\n")
            file_handle.write(f"Testbench: {BEST_PARAMETERS.get('test_benches', [])}\n")
            file_handle.write(f"窗口大小: {WINDOW_SIZE}\n")
            file_handle.write(f"随机释放N因子: {RANDOM_FREE_N_FACTOR}\n")
            file_handle.write("\n评估指标 (表格):\n")
            metrics = model_artifacts['evaluation_metrics']
            max_metric_len = max(len(str(m)) for m in metrics.keys()) if metrics else 10
            for metric, value in metrics.items():
                if isinstance(value, dict):
                    continue
                if isinstance(value, float):
                    file_handle.write(f"  {metric:<{max_metric_len}} : {value:.4f}\n")
                else:
                    file_handle.write(f"  {metric:<{max_metric_len}} : {value}\n")
            if 'classification_report' in metrics and isinstance(metrics['classification_report'], dict):
                file_handle.write(f"\nclassification_report (表格):\n")
                headers = ["precision", "recall", "f1-score", "support"]
                class_report = metrics['classification_report']
                class_labels = [k for k in class_report.keys() if k not in ("accuracy", "macro avg", "weighted avg")]
                class_labels += [k for k in ("macro avg", "weighted avg") if k in class_report]
                header_row = f"{'':<12}" + ''.join([f"{h:<12}" for h in headers])
                file_handle.write(header_row + "\n")
                for label in class_labels:
                    row = class_report[label]
                    row_str = f"{label:<12}"
                    for h in headers:
                        val = row.get(h, "")
                        if isinstance(val, float):
                            row_str += f"{val:<12.4f}"
                        else:
                            row_str += f"{val:<12}"
                    file_handle.write(row_str + "\n")
                if "accuracy" in class_report:
                    file_handle.write(f"{'accuracy':<12}{'':<36}{class_report['accuracy']:<12.4f}\n")
            if 'f1-score_true' in metrics or 'f1-score_false' in metrics:
                file_handle.write("\n")
                if 'f1-score_true' in metrics:
                    file_handle.write(f"  {'f1-score_true':<{max_metric_len}} : {metrics['f1-score_true']:.4f}\n")
                if 'f1-score_false' in metrics:
                    file_handle.write(f"  {'f1-score_false':<{max_metric_len}} : {metrics['f1-score_false']:.4f}\n")
            if model_artifacts.get('feature_importance'):
                file_handle.write("\nAll Feature Importances:\n")
                all_features_sorted = sorted(model_artifacts['feature_importance'].items(), 
                                    key=lambda x: x[1], reverse=True)
                for name, importance in all_features_sorted:
                    file_handle.write(f"  {name}: {importance:.4f}\n")
        # 写入训练日志
        with open(log_filename, 'w', encoding='utf-8') as f:
            write_metrics_tables(f)
        # 同步写入到 trainntest.log
        with open(trainntest_log_path, 'a', encoding='utf-8') as f:
            write_metrics_tables(f)
        
        logging.info(f"   训练日志: {log_filename}")

        # 根据accuracy筛选出模型的Tier
        evaluate_model_tier(model_artifacts, model_dir)
        
    except Exception as e:
        logging.info(f"⚠️ 保存模型失败: {str(e)}")
        import traceback
        traceback.print_exc()
