"""
model.py

时序内存泄漏预测模型训练和推理模块
基于mlma.py的时序特征提取架构
"""
import os
import sys
import pickle
import logging
import numpy as np
import pandas as pd
from datetime import datetime
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import (
    classification_report, confusion_matrix, accuracy_score,
    mean_squared_error, r2_score, mean_absolute_error
)
import time

# 导入mlma.py的相关类和函数
try:
    from mlma import (
        final_features, 
        prepare_temporal_training_data,
        TemporalLeakPredictor,
        export_temporal_features_for_analysis,
        get_temporal_feature_sequence,
        analyze_allocation_site_trend
    )
except ImportError:
    print("Warning: Could not import mlma functions. Make sure mlma.py is in the same directory.")

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'temporal_model.pkl')
ARTIFACTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'temporal_model_artifacts.pkl')

def setup_logging(log_dir):
    """设置日志记录"""
    os.makedirs(log_dir, exist_ok=True)
    log_filename = os.path.join(log_dir, 'temporal_model_training.log')
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_filename, encoding='utf-8', mode='w'),
            logging.StreamHandler(sys.stdout)
        ],
        force=True
    )
    
    return log_filename

def train_temporal_leak_model(window_size=10, prediction_horizon=1, test_size=0.2, auto_mode=True):
    """
    训练时序内存泄漏预测模型
    
    Args:
        window_size: 历史窗口大小
        prediction_horizon: 预测未来多少个epoch
        test_size: 测试集比例
        auto_mode: 自动模式
    
    Returns:
        model_artifacts: 训练好的模型和相关信息
    """
    # 设置日志记录
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model')
    log_filename = setup_logging(log_dir)
    logger = logging.getLogger(__name__)
    
    start_time = datetime.now()
    logger.info("="*80)
    logger.info(f"时序模型训练开始: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("="*80)
    
    try:
        # 检查是否有数据
        if not final_features:
            logger.error("No data in final_features. Please run data collection first.")
            return None
        
        logger.info(f"发现数据: {len(final_features)} 个进程")
        for pid, sites in final_features.items():
            logger.info(f"  PID {pid}: {len(sites)} 个allocation sites")
        
        # 准备时序训练数据
        logger.info("准备时序训练数据...")
        training_samples = prepare_temporal_training_data(
            window_size=window_size, 
            prediction_horizon=prediction_horizon
        )
        
        if len(training_samples) == 0:
            logger.error("No training samples generated. Check data quality.")
            return None
        
        logger.info(f"生成 {len(training_samples)} 个训练样本")
        
        # 分析样本标签分布
        labels = [sample['label'] for sample in training_samples]
        label_counts = pd.Series(labels).value_counts()
        logger.info(f"标签分布: {dict(label_counts)}")
        
        # 创建时序预测器
        predictor = TemporalLeakPredictor(
            window_size=window_size, 
            prediction_horizon=prediction_horizon
        )
        
        # 分割训练和测试数据
        if len(training_samples) < 10:
            logger.warning("训练样本太少，使用所有数据进行训练")
            train_samples = training_samples
            test_samples = []
        else:
            split_point = int(len(training_samples) * (1 - test_size))
            train_samples = training_samples[:split_point]
            test_samples = training_samples[split_point:]
        
        logger.info(f"训练样本: {len(train_samples)}, 测试样本: {len(test_samples)}")
        
        # 训练模型
        logger.info("开始训练时序模型...")
        success = predictor.train(train_samples)
        
        if not success:
            logger.error("模型训练失败")
            return None
        
        logger.info("模型训练完成")
        
        # 评估模型（如果有测试数据）
        if test_samples:
            logger.info("评估模型性能...")
            evaluate_temporal_model(predictor, test_samples, logger)
        
        # 分析特征重要性
        if train_samples:
            analyze_feature_importance(predictor, train_samples, logger)
        
        # 保存模型
        model_artifacts = {
            'predictor': predictor,
            'window_size': window_size,
            'prediction_horizon': prediction_horizon,
            'training_samples_count': len(train_samples),
            'test_samples_count': len(test_samples),
            'label_distribution': dict(label_counts),
            'training_timestamp': time.time(),
            'feature_names': list(training_samples[0]['history_window'][0].keys()) if training_samples else [],
            'model_version': '2.0_temporal'
        }
        
        # 保存到文件
        os.makedirs(os.path.dirname(ARTIFACTS_PATH), exist_ok=True)
        with open(ARTIFACTS_PATH, 'wb') as f:
            pickle.dump(model_artifacts, f)
        
        logger.info(f"模型已保存到: {ARTIFACTS_PATH}")
        
        end_time = datetime.now()
        training_duration = (end_time - start_time).total_seconds()
        logger.info(f"训练完成，耗时: {training_duration:.2f} 秒")
        
        return model_artifacts
        
    except Exception as e:
        logger.error(f"训练过程中发生错误: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return None

def evaluate_temporal_model(predictor, test_samples, logger):
    """评估时序模型性能"""
    try:
        # 准备测试数据
        X_test, y_test = predictor.prepare_sequences(test_samples)
        
        if len(X_test) == 0:
            logger.warning("没有测试数据可用于评估")
            return
        
        # 标准化测试数据
        n_samples, n_timesteps, n_features = X_test.shape
        X_test_reshaped = X_test.reshape(-1, n_features)
        X_test_scaled = predictor.feature_scaler.transform(X_test_reshaped)
        X_test_scaled = X_test_scaled.reshape(n_samples, n_timesteps, n_features)
        
        # 预测
        X_test_flattened = X_test_scaled.reshape(n_samples, -1)
        y_pred = predictor.model.predict(X_test_flattened)
        y_pred_proba = predictor.model.predict_proba(X_test_flattened)[:, 1]
        
        # 计算指标
        accuracy = accuracy_score(y_test, y_pred)
        
        logger.info("模型性能评估:")
        logger.info(f"  准确率: {accuracy:.4f}")
        
        # 分类报告
        logger.info("分类报告:")
        report = classification_report(y_test, y_pred, target_names=['Normal', 'Leak'])
        for line in report.split('\n'):
            if line.strip():
                logger.info(f"  {line}")
        
        # 混淆矩阵
        cm = confusion_matrix(y_test, y_pred)
        logger.info(f"混淆矩阵:")
        logger.info(f"  [[TN={cm[0,0]}, FP={cm[0,1]}],")
        logger.info(f"   [FN={cm[1,0]}, TP={cm[1,1]}]]")
        
        # 概率分布统计
        logger.info(f"预测概率统计:")
        logger.info(f"  最小值: {y_pred_proba.min():.4f}")
        logger.info(f"  最大值: {y_pred_proba.max():.4f}")
        logger.info(f"  平均值: {y_pred_proba.mean():.4f}")
        logger.info(f"  标准差: {y_pred_proba.std():.4f}")
        
    except Exception as e:
        logger.error(f"模型评估失败: {str(e)}")

def analyze_feature_importance(predictor, training_samples, logger):
    """分析特征重要性"""
    try:
        if hasattr(predictor.model, 'feature_importances_'):
            feature_names = list(training_samples[0]['history_window'][0].keys())
            n_timesteps = len(training_samples[0]['history_window'])
            
            # 创建时序特征名称
            temporal_feature_names = []
            for t in range(n_timesteps):
                for feature_name in feature_names:
                    temporal_feature_names.append(f"{feature_name}_t{t}")
            
            importances = predictor.model.feature_importances_
            feature_importance_df = pd.DataFrame({
                'feature': temporal_feature_names,
                'importance': importances
            }).sort_values('importance', ascending=False)
            
            logger.info("特征重要性 (Top 10):")
            for _, row in feature_importance_df.head(10).iterrows():
                logger.info(f"  {row['feature']}: {row['importance']:.4f}")
                
    except Exception as e:
        logger.error(f"特征重要性分析失败: {str(e)}")

# 加载和预测函数
def load_temporal_model(model_path=ARTIFACTS_PATH):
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

def predict_allocation_site_leak(model_artifacts, pid, alloc_site_addr):
    """预测特定allocation site的泄漏概率"""
    try:
        if model_artifacts is None:
            return None
            
        predictor = model_artifacts['predictor']
        prediction = predictor.predict_leak_probability(pid, alloc_site_addr)
        
        return prediction
        
    except Exception as e:
        print(f"预测失败: {str(e)}")
        return None

def batch_predict_process_leaks(model_artifacts, pid):
    """批量预测进程中所有allocation sites的泄漏概率"""
    try:
        if model_artifacts is None:
            return []
            
        predictor = model_artifacts['predictor']
        predictions = predictor.batch_predict_all_sites(pid)
        
        return predictions
        
    except Exception as e:
        print(f"批量预测失败: {str(e)}")
        return []

# 兼容性函数（保持与旧版本的接口兼容）
def load_model(model_path=ARTIFACTS_PATH):
    """兼容性函数，调用新的load_temporal_model"""
    return load_temporal_model(model_path)

def predict_with_model(model_artifacts, new_data):
    """兼容性函数，使用时序模型进行预测"""
    try:
        if isinstance(new_data, dict) and 'pid' in new_data and 'alloc_site' in new_data:
            return predict_allocation_site_leak(
                model_artifacts, 
                new_data['pid'], 
                new_data['alloc_site']
            )
        else:
            print("新数据格式不支持，请使用 predict_allocation_site_leak 函数")
            return None
            
    except Exception as e:
        print(f"兼容性预测失败: {str(e)}")
        return None

# 主训练函数（兼容旧接口）
def model_training(features=None, target=None, leak_threshold=0.1, auto_mode=True, 
                  use_history=True, history_window=10):
    """兼容性训练函数，调用新的时序模型训练"""
    print("使用新的时序模型训练架构...")
    return train_temporal_leak_model(
        window_size=history_window,
        prediction_horizon=1,
        auto_mode=auto_mode
    )
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_squared_error, r2_score, mean_absolute_error, explained_variance_score
from sklearn.model_selection import GridSearchCV
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import joblib
import pickle
import os
import logging
from datetime import datetime
import sys

MODEL_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'final_model.pkl')
ARTIFACTS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'model_artifacts.pkl')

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
            logging.StreamHandler(sys.stdout)  # 同时输出到控制台
        ],
        force=True  # 强制重新配置
    )
    
    return log_filename

    return model_artifacts

def train_temporal_leak_model(window_size=10, prediction_horizon=1, test_size=0.2, auto_mode=True):
    """
    训练时序内存泄漏预测模型
    
    Args:
        window_size: 历史窗口大小
        prediction_horizon: 预测未来多少个epoch
        test_size: 测试集比例
        auto_mode: 自动模式
    
    Returns:
        model_artifacts: 训练好的模型和相关信息
    """
    # 设置日志记录
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model')
    log_filename = setup_logging(log_dir)
    logger = logging.getLogger(__name__)
    
    start_time = datetime.now()
    logger.info("="*80)
    logger.info(f"时序模型训练开始: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("="*80)
    
    try:
        # 检查是否有数据
        if not final_features:
            logger.error("No data in final_features. Please run data collection first.")
            return None
        
        logger.info(f"发现数据: {len(final_features)} 个进程")
        for pid, sites in final_features.items():
            logger.info(f"  PID {pid}: {len(sites)} 个allocation sites")
        
        # 准备时序训练数据
        logger.info("准备时序训练数据...")
        training_samples = prepare_temporal_training_data(
            window_size=window_size, 
            prediction_horizon=prediction_horizon
        )
        
        if len(training_samples) == 0:
            logger.error("No training samples generated. Check data quality.")
            return None
        
        logger.info(f"生成 {len(training_samples)} 个训练样本")
        
        # 分析样本标签分布
        labels = [sample['label'] for sample in training_samples]
        label_counts = pd.Series(labels).value_counts()
        logger.info(f"标签分布: {dict(label_counts)}")
        
        # 创建时序预测器
        predictor = TemporalLeakPredictor(
            window_size=window_size, 
            prediction_horizon=prediction_horizon
        )
        
        # 分割训练和测试数据
        if len(training_samples) < 10:
            logger.warning("训练样本太少，使用所有数据进行训练")
            train_samples = training_samples
            test_samples = []
        else:
            split_point = int(len(training_samples) * (1 - test_size))
            train_samples = training_samples[:split_point]
            test_samples = training_samples[split_point:]
        
        logger.info(f"训练样本: {len(train_samples)}, 测试样本: {len(test_samples)}")
        
        # 训练模型
        logger.info("开始训练时序模型...")
        success = predictor.train(train_samples)
        
        if not success:
            logger.error("模型训练失败")
            return None
        
        logger.info("模型训练完成")
        
        # 评估模型（如果有测试数据）
        if test_samples:
            logger.info("评估模型性能...")
            evaluate_temporal_model(predictor, test_samples, logger)
        
        # 保存模型
        model_artifacts = {
            'predictor': predictor,
            'window_size': window_size,
            'prediction_horizon': prediction_horizon,
            'training_samples_count': len(train_samples),
            'test_samples_count': len(test_samples),
            'label_distribution': dict(label_counts),
            'training_timestamp': time.time(),
            'feature_names': list(training_samples[0]['history_window'][0].keys()) if training_samples else [],
            'model_version': '2.0_temporal'
        }
        
        # 保存到文件
        os.makedirs(os.path.dirname(ARTIFACTS_PATH), exist_ok=True)
        with open(ARTIFACTS_PATH, 'wb') as f:
            pickle.dump(model_artifacts, f)
        
        logger.info(f"模型已保存到: {ARTIFACTS_PATH}")
        
        end_time = datetime.now()
        training_duration = (end_time - start_time).total_seconds()
        logger.info(f"训练完成，耗时: {training_duration:.2f} 秒")
        
        return model_artifacts
        
    except Exception as e:
        logger.error(f"训练过程中发生错误: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return None


# 辅助函数（用于调试和分析）
def predict_with_legacy_model(model_artifacts, new_data):
    """
    兼容性函数，使用旧版模型进行预测
    
    Args:
        model_artifacts: 从load_model返回的模型信息  
        new_data: 新的特征数据
        
    Returns:
        predictions: 预测结果
        probabilities: 预测概率（如果是分类问题）
    """
    try:
        if model_artifacts is None:
            print("模型未加载，无法进行预测")
            return None, None
            
        model = model_artifacts['model']
        
        # 处理不同类型的输入
        if isinstance(new_data, list):
            if len(new_data) == 0:
                print("输入数据为空")
                return None, None
            
            if isinstance(new_data[0], dict):
                new_data_df = pd.DataFrame(new_data)
                print(f"成功将 {len(new_data)} 个样本的字典列表转换为DataFrame进行预测")
            else:
                print("不支持的数据格式")
                return None, None
        elif isinstance(new_data, dict):
            new_data_df = pd.DataFrame([new_data])
            print("成功将单个字典转换为DataFrame进行预测")
        else:
            new_data_df = new_data
        
        # 确保特征顺序正确
        expected_features = model_artifacts['feature_names']
        if list(new_data_df.columns) != expected_features:
            print("警告: 特征顺序或名称不匹配，尝试重新排序...")
            missing_features = set(expected_features) - set(new_data_df.columns)
            extra_features = set(new_data_df.columns) - set(expected_features)
            
            if missing_features:
                print(f"缺失特征: {missing_features}")
                for feature in missing_features:
                    new_data_df[feature] = 0
                    
            if extra_features:
                print(f"额外特征(将被忽略): {extra_features}")
            
            new_data_df = new_data_df[expected_features]
        
        # 预处理（如果模型包含预处理器）
        X_processed = new_data_df.values
        if 'imputer' in model_artifacts:
            X_processed = model_artifacts['imputer'].transform(X_processed)
        if 'scaler' in model_artifacts:
            X_processed = model_artifacts['scaler'].transform(X_processed)
        
        # 预测
        predictions = model.predict(X_processed)
        probabilities = model.predict_proba(X_processed) if hasattr(model, 'predict_proba') else None
        
        return predictions, probabilities
        
    except Exception as e:
        print(f"兼容性预测失败: {e}")
        import traceback
        traceback.print_exc()
        return None, None

def train_lsan_supervised_model(training_samples, test_size=0.2, model_type='regression'):
    """训练基于LSAN检测结果的监督学习模型
    
    Args:
        training_samples: prepare_lsan_supervised_training_data()生成的训练样本
        test_size: 测试集比例
        model_type: 'regression' 或 'classification'
    
    Returns:
        model_artifacts: 训练好的模型和相关信息
    """
    import pandas as pd
    import numpy as np
    from sklearn.model_selection import train_test_split
    from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import (
        mean_squared_error, r2_score, mean_absolute_error,
        accuracy_score, classification_report, confusion_matrix
    )
    import logging
    
    if not training_samples:
        print("No training samples provided")
        return None
    
    print(f"Training {model_type} model with {len(training_samples)} samples")
    
    # 构建特征矩阵和标签向量
    feature_vectors = []
    labels = []
    sample_info = []
    
    for sample in training_samples:
        # 将每个allocation site的特征展平为一个特征向量
        sample_features = sample['features']
        
        # 聚合所有allocation sites的特征
        if sample_features:
            # 方案1：对所有allocation sites的特征求平均
            aggregated_features = aggregate_allocation_site_features(sample_features)
            feature_vectors.append(aggregated_features)
            
            if model_type == 'regression':
                labels.append(sample['leak_bytes'])
            else:  # classification
                labels.append(sample['has_leak'])
            
            sample_info.append({
                'pid': sample['pid'], 
                'timestamp': sample['detection_timestamp'],
                'num_sites': len(sample_features)
            })
    
    if not feature_vectors:
        print("No valid feature vectors extracted")
        return None
    
    # 转换为numpy数组
    X = np.array(feature_vectors)
    y = np.array(labels)
    
    print(f"Feature matrix shape: {X.shape}")
    print(f"Label distribution: {np.bincount(y) if model_type == 'classification' else f'mean={np.mean(y):.2f}, std={np.std(y):.2f}'}")
    
    # 分割训练和测试集
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=42, 
        stratify=y if model_type == 'classification' else None
    )
    
    # 特征标准化
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)
    
    # 选择和训练模型
    if model_type == 'regression':
        model = RandomForestRegressor(n_estimators=100, random_state=42)
        model.fit(X_train_scaled, y_train)
        
        # 评估
        y_pred = model.predict(X_test_scaled)
        mse = mean_squared_error(y_test, y_pred)
        r2 = r2_score(y_test, y_pred)
        mae = mean_absolute_error(y_test, y_pred)
        
        print(f"Regression Results:")
        print(f"  MSE: {mse:.4f}")
        print(f"  R²: {r2:.4f}")
        print(f"  MAE: {mae:.4f}")
        
        evaluation_metrics = {'mse': mse, 'r2': r2, 'mae': mae}
        
    else:  # classification
        model = RandomForestClassifier(n_estimators=100, random_state=42)
        model.fit(X_train_scaled, y_train)
        
        # 评估
        y_pred = model.predict(X_test_scaled)
        accuracy = accuracy_score(y_test, y_pred)
        
        print(f"Classification Results:")
        print(f"  Accuracy: {accuracy:.4f}")
        print(f"  Classification Report:")
        print(classification_report(y_test, y_pred))
        
        evaluation_metrics = {
            'accuracy': accuracy,
            'classification_report': classification_report(y_test, y_pred, output_dict=True)
        }
    
    # 特征重要性分析
    feature_names = get_aggregated_feature_names()
    if hasattr(model, 'feature_importances_'):
        feature_importance = dict(zip(feature_names, model.feature_importances_))
        top_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)[:10]
        print(f"\nTop 10 Important Features:")
        for name, importance in top_features:
            print(f"  {name}: {importance:.4f}")
    
    # 保存模型
    model_artifacts = {
        'model': model,
        'scaler': scaler,
        'model_type': model_type,
        'feature_names': feature_names,
        'evaluation_metrics': evaluation_metrics,
        'training_info': {
            'n_samples': len(training_samples),
            'n_features': X.shape[1],
            'n_train': len(X_train),
            'n_test': len(X_test),
        },
        'training_timestamp': time.time(),
        'model_version': '1.0_lsan_supervised'
    }
    
    return model_artifacts

def aggregate_allocation_site_features(sample_features):
    """聚合多个allocation site的特征为单个特征向量
    
    Args:
        sample_features: {alloc_site_addr: features_dict} 字典
    
    Returns:
        aggregated_features: 聚合后的特征向量
    """
    if not sample_features:
        return []
    
    # 获取所有特征名称
    all_feature_names = set()
    for features in sample_features.values():
        all_feature_names.update(features.keys())
    
    feature_names = sorted(all_feature_names)
    
    # 计算聚合特征
    aggregated = []
    
    for feature_name in feature_names:
        values = []
        for features in sample_features.values():
            value = features.get(feature_name, 0)
            if isinstance(value, (int, float)) and not np.isnan(value):
                values.append(value)
        
        if values:
            # 计算统计特征
            aggregated.extend([
                np.mean(values),    # 均值
                np.std(values),     # 标准差
                np.max(values),     # 最大值
                np.min(values),     # 最小值
                len(values)         # 有效值数量
            ])
        else:
            aggregated.extend([0, 0, 0, 0, 0])
    
    return aggregated

def get_aggregated_feature_names():
    """获取聚合特征的名称列表"""
    # 这里需要根据实际的特征名称来构建
    # 简化版本，实际使用时需要动态生成
    base_features = [
        'current_num_allocs', 'current_num_frees', 'current_size_alloc',
        'current_size_free', 'current_net_memory', 'current_net_objects',
        'alloc_trend', 'free_trend', 'memory_trend', 'alloc_mean',
        'alloc_std', 'memory_mean', 'memory_std', 'window_length'
    ]
    
    feature_names = []
    for base_name in base_features:
        for stat in ['mean', 'std', 'max', 'min', 'count']:
            feature_names.append(f"{base_name}_{stat}")
    
    return feature_names
