"""
model_training.py

To train a machine learning model for regression tasks.
"""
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

def enhance_features_with_history(current_sample, history_samples, position):
    """
    使用历史样本增强当前样本的特征
    
    Args:
        current_sample: 当前样本字典
        history_samples: 历史样本DataFrame
        position: 当前样本在整个序列中的位置
    
    Returns:
        enhanced_sample: 增强后的特征字典
    """
    enhanced_sample = current_sample.copy()
    
    # 添加时间位置信息
    enhanced_sample['time_position'] = position
    
    # 计算历史特征的统计信息
    if len(history_samples) > 0:
        # 内存分配趋势
        if 'total_alloc' in history_samples.columns:
            alloc_history = history_samples['total_alloc'].values
            if len(alloc_history) > 1:
                enhanced_sample['alloc_trend'] = alloc_history[-1] - alloc_history[0]
                enhanced_sample['alloc_slope'] = np.polyfit(range(len(alloc_history)), alloc_history, 1)[0]
            else:
                enhanced_sample['alloc_trend'] = 0
                enhanced_sample['alloc_slope'] = 0
        
        # 内存大小趋势
        if 'max_alloc_size' in history_samples.columns:
            size_history = history_samples['max_alloc_size'].values
            if len(size_history) > 1:
                enhanced_sample['size_trend'] = size_history[-1] - size_history[0]
                enhanced_sample['size_slope'] = np.polyfit(range(len(size_history)), size_history, 1)[0]
            else:
                enhanced_sample['size_trend'] = 0
                enhanced_sample['size_slope'] = 0
        
        # 回收率趋势
        if 'recycle_ratio' in history_samples.columns:
            recycle_history = history_samples['recycle_ratio'].values
            if len(recycle_history) > 1:
                enhanced_sample['recycle_trend'] = recycle_history[-1] - recycle_history[0]
                enhanced_sample['recycle_slope'] = np.polyfit(range(len(recycle_history)), recycle_history, 1)[0]
                enhanced_sample['recycle_volatility'] = np.std(recycle_history)
            else:
                enhanced_sample['recycle_trend'] = 0
                enhanced_sample['recycle_slope'] = 0
                enhanced_sample['recycle_volatility'] = 0
        
        # 频率变化
        if 'frequency' in history_samples.columns:
            freq_history = history_samples['frequency'].values
            if len(freq_history) > 1:
                enhanced_sample['freq_trend'] = freq_history[-1] - freq_history[0]
                enhanced_sample['freq_volatility'] = np.std(freq_history)
            else:
                enhanced_sample['freq_trend'] = 0
                enhanced_sample['freq_volatility'] = 0
        
        # 移动平均特征
        window_size = min(3, len(history_samples))
        if 'recycle_ratio' in history_samples.columns:
            recent_recycle = history_samples['recycle_ratio'].tail(window_size).mean()
            enhanced_sample['recycle_ma'] = recent_recycle
        
        # 碎片化趋势
        if 'fragmentation' in history_samples.columns:
            frag_history = history_samples['fragmentation'].values
            if len(frag_history) > 1:
                enhanced_sample['frag_trend'] = frag_history[-1] - frag_history[0]
            else:
                enhanced_sample['frag_trend'] = 0
    else:
        # 如果没有历史数据，设置默认值
        enhanced_sample.update({
            'alloc_trend': 0, 'alloc_slope': 0,
            'size_trend': 0, 'size_slope': 0,
            'recycle_trend': 0, 'recycle_slope': 0, 'recycle_volatility': 0,
            'freq_trend': 0, 'freq_volatility': 0,
            'recycle_ma': current_sample.get('recycle_ratio', 0),
            'frag_trend': 0
        })
    
    return enhanced_sample

def model_training(features: list, target=None, leak_threshold=0.1, auto_mode=True, use_history=True, history_window=5):
    """
    训练机器学习模型
    
    Args:
        features: 特征数据列表
        target: 目标变量（可选）
        leak_threshold: 泄漏阈值
        auto_mode: 自动模式
        use_history: 是否使用历史状态增强特征
        history_window: 历史窗口大小
    """
    # 设置日志记录
    log_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model')
    log_filename = setup_logging(log_dir)
    logger = logging.getLogger(__name__)
    
    # 记录训练开始时间
    start_time = datetime.now()
    logger.info("="*80)
    logger.info(f"模型训练开始: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info("="*80)
    
    # 记录训练参数
    logger.info("训练参数:")
    logger.info(f"  - 样本数量: {len(features) if isinstance(features, list) else 'DataFrame'}")
    logger.info(f"  - 泄漏阈值: {leak_threshold}")
    logger.info(f"  - 自动模式: {auto_mode}")
    logger.info(f"  - 使用历史增强: {use_history}")
    logger.info(f"  - 历史窗口大小: {history_window}")
    logger.info("")
    
    try:
        # 处理字典列表格式的features
        if isinstance(features, list) and len(features) > 0 and isinstance(features[0], dict):
            # 将字典列表转换为pandas DataFrame
            features_df = pd.DataFrame(features)
            print(f"成功将 {len(features)} 个样本的字典列表转换为DataFrame")
            print(f"特征列: {list(features_df.columns)}")
        else:
            # 假设已经是DataFrame格式
            features_df = features
        
        # 如果启用历史状态增强，则增加时间序列特征
        if use_history and len(features_df) > history_window:
            print(f"启用历史状态增强，历史窗口大小: {history_window}")
            enhanced_features_list = []
            
            for i in range(history_window, len(features_df)):
                # 获取当前样本和历史样本
                current_sample = features_df.iloc[i].to_dict()
                history_samples = features_df.iloc[i-history_window:i]
                
                # 增强当前样本的特征
                enhanced_sample = enhance_features_with_history(current_sample, history_samples, i)
                enhanced_features_list.append(enhanced_sample)
            
            # 使用增强后的特征
            features_df = pd.DataFrame(enhanced_features_list)
            print(f"历史状态增强后的样本数量: {len(features_df)}")
            print(f"增强后的特征列: {list(features_df.columns)}")
        
        # 处理目标变量
        if target is None:
            # 默认使用recycle_ratio计算泄漏率
            if 'recycle_ratio' not in features_df.columns:
                raise ValueError("features中必须包含'recycle_ratio'列，或者提供target参数")
            
            # 计算泄漏率作为标签：1 - recycle_ratio
            y = 1 - features_df['recycle_ratio'].values
            target_column = 'recycle_ratio'
            
            # 从特征中移除recycle_ratio，避免数据泄漏
            features_clean = features_df.drop('recycle_ratio', axis=1)
            
            print("使用 recycle_ratio 计算泄漏率作为目标变量")
            logger.info("使用 recycle_ratio 计算泄漏率作为目标变量")
            
        elif isinstance(target, str):
            # 使用指定的列作为目标变量
            if target not in features_df.columns:
                raise ValueError(f"指定的目标列 '{target}' 不存在于features中")
            
            y = features_df[target].values
            target_column = target
            
            # 从特征中移除目标列
            features_clean = features_df.drop(target, axis=1)
            
            print(f"使用 {target} 作为目标变量")
            logger.info(f"使用 {target} 作为目标变量")
            
        else:
            # 使用提供的target数组
            y = target.values if hasattr(target, 'values') else target
            target_column = 'custom_target'
            features_clean = features_df
            
            print("使用自定义目标变量")
            logger.info("使用自定义目标变量")

        # 处理特征数据，确保所有列都是数值型
        print("检查和清理特征数据...")
        for col in features_clean.columns:
            # 检查列中是否有非数值类型的数据
            if len(features_clean) > 0:
                sample_value = features_clean[col].iloc[0]
                if isinstance(sample_value, (list, tuple, dict)):
                    print(f"警告: 特征 '{col}' 包含非数值类型数据 ({type(sample_value)})，将被移除")
                    features_clean = features_clean.drop(col, axis=1)
                elif not pd.api.types.is_numeric_dtype(features_clean[col]):
                    print(f"警告: 特征 '{col}' 不是数值类型，尝试转换...")
                    try:
                        features_clean[col] = pd.to_numeric(features_clean[col], errors='coerce')
                    except:
                        print(f"特征 '{col}' 无法转换为数值类型，将被移除")
                        features_clean = features_clean.drop(col, axis=1)
        
        # 转换为numpy数组
        X = features_clean.values
        feature_names = features_clean.columns
        
        print(f"清理后的特征列: {list(feature_names)}")
        logger.info(f"清理后的特征列: {list(feature_names)}")

        # 检查数据形状
        print(f"特征矩阵形状: {X.shape}")
        logger.info(f"特征矩阵形状: {X.shape}")
        print(f"目标变量形状: {y.shape}")
        logger.info(f"目标变量形状: {y.shape}")
        
        # 检查是否有缺失值
        missing_features = pd.isna(X).sum().sum()
        missing_target = pd.isna(y).sum()
        print(f"特征矩阵缺失值: {missing_features}")
        logger.info(f"特征矩阵缺失值: {missing_features}")
        print(f"目标变量缺失值: {missing_target}")
        logger.info(f"目标变量缺失值: {missing_target}")
        
        # 检查数据质量
        if X.shape[0] < 100:
            print("警告: 样本数量较少 (<100)，可能影响模型性能")
            logger.warning("样本数量较少 (<100)，可能影响模型性能")
        if missing_features > X.shape[0] * X.shape[1] * 0.1:
            print("警告: 缺失值比例较高 (>10%)，建议检查数据质量")
            logger.warning("缺失值比例较高 (>10%)，建议检查数据质量")
        
        # 显示目标变量的统计信息
        print(f"目标变量统计信息:")
        logger.info("目标变量统计信息:")
        print(f"  最小值: {y.min():.4f}")
        logger.info(f"  最小值: {y.min():.4f}")
        print(f"  最大值: {y.max():.4f}")
        logger.info(f"  最大值: {y.max():.4f}")
        print(f"  平均值: {y.mean():.4f}")
        logger.info(f"  平均值: {y.mean():.4f}")
        print(f"  标准差: {y.std():.4f}")
        logger.info(f"  标准差: {y.std():.4f}")
        
        print("使用连续值标签进行回归训练")
        logger.info("使用连续值标签进行回归训练")
        
        # 使用回归模型
        model_class = RandomForestRegressor
        model_params = {
            'n_estimators': 100,
            'max_depth': 5,
            'random_state': 42
        }
        scoring = 'neg_mean_squared_error'
        
        # 处理缺失值
        from sklearn.impute import SimpleImputer
        imputer = SimpleImputer(strategy='mean')
        X = imputer.fit_transform(X)
        
        # 特征标准化
        from sklearn.preprocessing import StandardScaler
        scaler = StandardScaler()
        X = scaler.fit_transform(X)

        # 首先分割出测试集（保持数据纯净）
        try:
            X_temp, X_test, y_temp, y_test = train_test_split(
                X, y, test_size=0.15, random_state=42, stratify=y
            )
            print("使用分层采样分割数据集")
        except ValueError as e:
            # 如果分层采样失败（比如某些类别样本太少），使用普通分割
            print(f"分层采样失败，使用随机分割: {e}")
            X_temp, X_test, y_temp, y_test = train_test_split(
                X, y, test_size=0.15, random_state=42
            )

        # 然后分割训练集和验证集
        try:
            X_train, X_val, y_train, y_val = train_test_split(
                X_temp, y_temp, test_size=0.2, random_state=42, stratify=y_temp
            )
        except ValueError:
            X_train, X_val, y_train, y_val = train_test_split(
                X_temp, y_temp, test_size=0.2, random_state=42
            )
        
        print(f"训练集大小: {X_train.shape}")
        logger.info(f"训练集大小: {X_train.shape}")
        print(f"验证集大小: {X_val.shape}")
        logger.info(f"验证集大小: {X_val.shape}")
        print(f"测试集大小: {X_test.shape}")
        logger.info(f"测试集大小: {X_test.shape}")

        # 初始化模型
        model = model_class(**model_params)
        logger.info(f"初始化模型: {model_class.__name__}")
        logger.info(f"模型参数: {model_params}")

        # 训练模型
        logger.info("开始训练基础模型...")
        model.fit(X_train, y_train)
        logger.info("基础模型训练完成")

        # 在验证集上评估
        val_preds = model.predict(X_val)
        
        print("\n验证集性能评估:")
        logger.info("\n验证集性能评估:")
        val_mse = mean_squared_error(y_val, val_preds)
        val_mae = mean_absolute_error(y_val, val_preds)
        val_rmse = np.sqrt(val_mse)
        val_r2 = r2_score(y_val, val_preds)
        val_evs = explained_variance_score(y_val, val_preds)
        
        print(f"均方误差 (MSE): {val_mse:.6f}")
        logger.info(f"均方误差 (MSE): {val_mse:.6f}")
        print(f"平均绝对误差 (MAE): {val_mae:.6f}")
        logger.info(f"平均绝对误差 (MAE): {val_mae:.6f}")
        print(f"均方根误差 (RMSE): {val_rmse:.6f}")
        logger.info(f"均方根误差 (RMSE): {val_rmse:.6f}")
        print(f"R²决定系数: {val_r2:.6f}")
        logger.info(f"R²决定系数: {val_r2:.6f}")
        print(f"解释方差分数: {val_evs:.6f}")
        logger.info(f"解释方差分数: {val_evs:.6f}")
        
        # 添加借鉴分类模型的额外指标
        from sklearn.metrics import max_error
        val_max_error = max_error(y_val, val_preds)
        
        # 计算平均绝对百分比误差 (MAPE)
        val_mape = np.mean(np.abs((y_val - val_preds) / np.maximum(np.abs(y_val), 1e-8))) * 100
        
        # 计算均值归一化均方根误差 (NRMSE)
        val_nrmse = val_rmse / (np.max(y_val) - np.min(y_val)) if np.max(y_val) != np.min(y_val) else 0
        
        # 计算拟合指数 (Index of Agreement)
        val_ia = 1 - np.sum((y_val - val_preds)**2) / np.sum((np.abs(val_preds - np.mean(y_val)) + np.abs(y_val - np.mean(y_val)))**2)
        
        print(f"最大误差 (Max Error): {val_max_error:.6f}")
        logger.info(f"最大误差 (Max Error): {val_max_error:.6f}")
        print(f"平均绝对百分比误差 (MAPE): {val_mape:.6f}%")
        logger.info(f"平均绝对百分比误差 (MAPE): {val_mape:.6f}%")
        print(f"归一化均方根误差 (NRMSE): {val_nrmse:.6f}")
        logger.info(f"归一化均方根误差 (NRMSE): {val_nrmse:.6f}")
        print(f"拟合指数 (Index of Agreement): {val_ia:.6f}")
        logger.info(f"拟合指数 (Index of Agreement): {val_ia:.6f}")
        
        # 计算预测值的分布统计
        val_pred_std = np.std(val_preds)
        val_pred_mean = np.mean(val_preds)
        val_true_std = np.std(y_val)
        val_true_mean = np.mean(y_val)
        print(f"预测值均值: {val_pred_mean:.6f}, 标准差: {val_pred_std:.6f}")
        logger.info(f"预测值均值: {val_pred_mean:.6f}, 标准差: {val_pred_std:.6f}")
        print(f"真实值均值: {val_true_mean:.6f}, 标准差: {val_true_std:.6f}")
        logger.info(f"真实值均值: {val_true_mean:.6f}, 标准差: {val_true_std:.6f}")

        # 定义参数网格 - 根据数据大小调整
        if X_train.shape[0] < 1000:
            # 小数据集使用较小的参数范围
            param_grid = {
                'n_estimators': [50, 100],
                'max_depth': [3, 5, 7],
                'min_samples_split': [2, 5],
                'min_samples_leaf': [1, 2],
                'max_features': ['sqrt', 'log2']
            }
        else:
            # 大数据集使用更大的参数范围
            param_grid = {
                'n_estimators': [100, 200, 300],
                'max_depth': [5, 7, 10, None],
                'min_samples_split': [2, 5, 10],
                'min_samples_leaf': [1, 2, 4],
                'max_features': ['sqrt', 'log2', None]
            }
        
        print(f"使用{'小' if X_train.shape[0] < 1000 else '大'}数据集参数网格")

        # 使用网格搜索
        grid_search = GridSearchCV(
            estimator=model_class(random_state=42),
            param_grid=param_grid,
            scoring=scoring,    # 根据模型类型选择评估指标
            cv=5,               # 5折交叉验证
            n_jobs=-1,          # 使用所有CPU核心
            verbose=1
        )

        # 执行网格搜索
        logger.info("开始执行网格搜索进行超参数优化...")
        logger.info(f"参数网格: {param_grid}")
        grid_search.fit(X_train, y_train)
        logger.info("网格搜索完成")

        # 输出最佳参数
        print("最佳参数组合:", grid_search.best_params_)
        logger.info(f"最佳参数组合: {grid_search.best_params_}")
        print("最佳验证分数:", grid_search.best_score_)
        logger.info(f"最佳验证分数: {grid_search.best_score_}")

        # 使用最佳模型
        best_model = grid_search.best_estimator_

        # features_importance_analyzing
        # 获取特征重要性
        feature_importances = best_model.feature_importances_
        
        # 创建DataFrame展示重要性
        importance_df = pd.DataFrame({
            'Feature': feature_names,
            'Importance': feature_importances
        }).sort_values('Importance', ascending=False)

        # 可视化特征重要性
        try:
            plt.figure(figsize=(12, 8))
            top_features = min(20, len(importance_df))
            plt.barh(range(top_features), importance_df['Importance'][:top_features])
            plt.yticks(range(top_features), importance_df['Feature'][:top_features])
            plt.title(f'Top {top_features} Important Features')
            plt.xlabel('Importance Score')
            plt.ylabel('Feature')
            plt.gca().invert_yaxis()  # 最重要的特征在顶部
            plt.tight_layout()
            
            if not auto_mode:
                plt.show()
            else:
                importance_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'feature_importance.png')
                plt.savefig(importance_path, dpi=300, bbox_inches='tight')
                print("特征重要性图已保存为 'feature_importance.png'")
                plt.close()
        except Exception as e:
            print(f"特征重要性可视化失败: {e}")

        # 在测试集上评估最终模型
        test_preds = best_model.predict(X_test)
        
        print("\n最终模型在测试集上的表现:")
        logger.info("\n最终模型在测试集上的表现:")
        test_mse = mean_squared_error(y_test, test_preds)
        test_mae = mean_absolute_error(y_test, test_preds)
        test_rmse = np.sqrt(test_mse)
        test_r2 = r2_score(y_test, test_preds)
        test_evs = explained_variance_score(y_test, test_preds)
        
        print(f"均方误差 (MSE): {test_mse:.6f}")
        logger.info(f"均方误差 (MSE): {test_mse:.6f}")
        print(f"平均绝对误差 (MAE): {test_mae:.6f}")
        logger.info(f"平均绝对误差 (MAE): {test_mae:.6f}")
        print(f"均方根误差 (RMSE): {test_rmse:.6f}")
        logger.info(f"均方根误差 (RMSE): {test_rmse:.6f}")
        print(f"R²决定系数: {test_r2:.6f}")
        logger.info(f"R²决定系数: {test_r2:.6f}")
        print(f"解释方差分数: {test_evs:.6f}")
        logger.info(f"解释方差分数: {test_evs:.6f}")
        
        # 添加借鉴分类模型的额外指标
        test_max_error = max_error(y_test, test_preds)
        
        # 计算平均绝对百分比误差 (MAPE)
        test_mape = np.mean(np.abs((y_test - test_preds) / np.maximum(np.abs(y_test), 1e-8))) * 100
        
        # 计算均值归一化均方根误差 (NRMSE)
        test_nrmse = test_rmse / (np.max(y_test) - np.min(y_test)) if np.max(y_test) != np.min(y_test) else 0
        
        # 计算拟合指数 (Index of Agreement)
        test_ia = 1 - np.sum((y_test - test_preds)**2) / np.sum((np.abs(test_preds - np.mean(y_test)) + np.abs(y_test - np.mean(y_test)))**2)
        
        print(f"最大误差 (Max Error): {test_max_error:.6f}")
        logger.info(f"最大误差 (Max Error): {test_max_error:.6f}")
        print(f"平均绝对百分比误差 (MAPE): {test_mape:.6f}%")
        logger.info(f"平均绝对百分比误差 (MAPE): {test_mape:.6f}%")
        print(f"归一化均方根误差 (NRMSE): {test_nrmse:.6f}")
        logger.info(f"归一化均方根误差 (NRMSE): {test_nrmse:.6f}")
        print(f"拟合指数 (Index of Agreement): {test_ia:.6f}")
        logger.info(f"拟合指数 (Index of Agreement): {test_ia:.6f}")
        
        # 计算预测值的分布统计
        test_pred_std = np.std(test_preds)
        test_pred_mean = np.mean(test_preds)
        test_true_std = np.std(y_test)
        test_true_mean = np.mean(y_test)
        print(f"预测值均值: {test_pred_mean:.6f}, 标准差: {test_pred_std:.6f}")
        logger.info(f"预测值均值: {test_pred_mean:.6f}, 标准差: {test_pred_std:.6f}")
        print(f"真实值均值: {test_true_mean:.6f}, 标准差: {test_true_std:.6f}")
        logger.info(f"真实值均值: {test_true_mean:.6f}, 标准差: {test_true_std:.6f}")
        
        # 计算预测准确性分析
        # 计算预测误差
        test_errors = test_preds - y_test
        test_abs_errors = np.abs(test_errors)
        
        print(f"\n预测误差分析:")
        logger.info("\n预测误差分析:")
        print(f"平均误差 (偏差): {np.mean(test_errors):.6f}")
        logger.info(f"平均误差 (偏差): {np.mean(test_errors):.6f}")
        print(f"误差标准差: {np.std(test_errors):.6f}")
        logger.info(f"误差标准差: {np.std(test_errors):.6f}")
        print(f"误差最大值: {np.max(test_abs_errors):.6f}")
        logger.info(f"误差最大值: {np.max(test_abs_errors):.6f}")
        print(f"误差最小值: {np.min(test_abs_errors):.6f}")
        logger.info(f"误差最小值: {np.min(test_abs_errors):.6f}")
        print(f"误差中位数: {np.median(test_abs_errors):.6f}")
        logger.info(f"误差中位数: {np.median(test_abs_errors):.6f}")
        
        # 计算百分位数误差
        error_percentiles = [90, 95, 99]
        for p in error_percentiles:
            percentile_error = np.percentile(test_abs_errors, p)
            print(f"{p}%分位数误差: {percentile_error:.6f}")
            logger.info(f"{p}%分位数误差: {percentile_error:.6f}")
        
        test_probs = None  # 回归模型没有概率

        # ROC曲线 - 跳过，因为这是回归问题
        print("回归问题，跳过ROC曲线绘制")
        logger.info("回归问题，跳过ROC曲线绘制")
        roc_auc = None

        # model_dump - 保存模型和相关信息
        try:
            # 确保模型目录存在
            os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
            
            # 保存模型
            joblib.dump(best_model, MODEL_PATH)

            # 同时保存特征工程信息
            model_artifacts = {
                'model': best_model,
                'feature_names': feature_names.tolist(),
                'imputer': imputer,  # 缺失值处理器
                'scaler': scaler,   # 标准化器
                'leak_threshold': leak_threshold,
                'use_binary': False,  # 只支持回归
                'version': '1.0',
                'training_params': {
                    'auto_mode': auto_mode,
                    'train_size': X_train.shape[0],
                    'n_features': X_train.shape[1],
                    'best_params': grid_search.best_params_,
                    'use_history': use_history,
                    'history_window': history_window
                },
                'metrics': {
                    'validation_metrics': {
                        'mse': val_mse,
                        'mae': val_mae,
                        'rmse': val_rmse,
                        'r2_score': val_r2,
                        'explained_variance': val_evs,
                        'max_error': val_max_error,
                        'mape': val_mape,
                        'nrmse': val_nrmse,
                        'index_of_agreement': val_ia
                    },
                    'test_metrics': {
                        'mse': test_mse,
                        'mae': test_mae,
                        'rmse': test_rmse,
                        'r2_score': test_r2,
                        'explained_variance': test_evs,
                        'max_error': test_max_error,
                        'mape': test_mape,
                        'nrmse': test_nrmse,
                        'index_of_agreement': test_ia,
                        'mean_error': np.mean(test_errors),
                        'error_std': np.std(test_errors),
                        'min_error': np.min(test_abs_errors),
                        'median_error': np.median(test_abs_errors),
                        'error_90_percentile': np.percentile(test_abs_errors, 90),
                        'error_95_percentile': np.percentile(test_abs_errors, 95),
                        'error_99_percentile': np.percentile(test_abs_errors, 99)
                    }
                }
            }

            with open(ARTIFACTS_PATH, 'wb') as f:
                pickle.dump(model_artifacts, f)
            
            # 记录训练结束时间
            end_time = datetime.now()
            training_duration = end_time - start_time
            
            logger.info("\n" + "="*80)
            logger.info("模型训练完成!")
            logger.info(f"训练结束时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
            logger.info(f"总耗时: {training_duration}")
            logger.info("="*80)
            
            logger.info("\n模型保存成功:")
            logger.info(f"- 主模型: {MODEL_PATH}")
            logger.info(f"- 完整信息: {ARTIFACTS_PATH}")
            logger.info(f"- 训练日志: {log_filename}")
            
            if auto_mode:
                importance_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'model', 'feature_importance.png')
                logger.info(f"- 特征重要性图: {importance_path}")
            
            print("\n模型保存成功:")
            print("- 主模型: 'final_model.pkl'")
            print("- 完整信息: 'model_artifacts.pkl'")
            print(f"- 训练日志: {log_filename}")
            if auto_mode:
                print("- 特征重要性图: 'feature_importance.png'")
            
        except Exception as e:
            logger.error(f"模型保存失败: {e}")
            print(f"模型保存失败: {e}")
            return best_model, None
        
        return best_model, model_artifacts
        
    except Exception as e:
        end_time = datetime.now()
        training_duration = end_time - start_time
        
        logger.error("\n" + "="*80)
        logger.error("模型训练失败!")
        logger.error(f"失败时间: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.error(f"耗时: {training_duration}")
        logger.error(f"错误信息: {str(e)}")
        logger.error("="*80)
        
        print(f"模型训练失败: {e}")
        import traceback
        traceback.print_exc()
        return None, None

def load_model(model_path=ARTIFACTS_PATH):
    """
    加载训练好的模型和相关信息
    
    Args:
        model_path: 模型文件路径
        
    Returns:
        model_artifacts: 包含模型和预处理器的字典
    """
    try:
        with open(model_path, 'rb') as f:
            model_artifacts = pickle.load(f)
        
        print("模型加载成功!")
        print(f"模型版本: {model_artifacts.get('version', 'Unknown')}")
        print(f"特征数量: {len(model_artifacts['feature_names'])}")
        print(f"训练样本数: {model_artifacts.get('training_params', {}).get('train_size', 'Unknown')}")
        
        return model_artifacts
    except Exception as e:
        print(f"模型加载失败: {e}")
        return None

def predict_with_model(model_artifacts, new_data):
    """
    使用加载的模型进行预测
    
    Args:
        model_artifacts: 从load_model返回的模型信息
        new_data: 新的特征数据 (pandas DataFrame 或字典列表或单个字典)
        
    Returns:
        predictions: 预测结果
        probabilities: 预测概率（如果是分类问题）
    """
    try:
        if model_artifacts is None:
            print("模型未加载，无法进行预测")
            return None, None
            
        model = model_artifacts['model']
        imputer = model_artifacts['imputer']
        scaler = model_artifacts['scaler']
        
        # 处理不同类型的输入
        if isinstance(new_data, list):
            if len(new_data) == 0:
                print("输入数据为空")
                return None, None
            
            # 检查是否为字典列表
            if isinstance(new_data[0], dict):
                # 将字典列表转换为pandas DataFrame
                new_data_df = pd.DataFrame(new_data)
                print(f"成功将 {len(new_data)} 个样本的字典列表转换为DataFrame进行预测")
            else:
                print("不支持的数据格式")
                return None, None
        elif isinstance(new_data, dict):
            # 单个字典转换为DataFrame
            new_data_df = pd.DataFrame([new_data])
            print("成功将单个字典转换为DataFrame进行预测")
        else:
            # 假设已经是DataFrame格式
            new_data_df = new_data
        
        # 确保特征顺序正确
        expected_features = model_artifacts['feature_names']
        if list(new_data_df.columns) != expected_features:
            print("警告: 特征顺序或名称不匹配，尝试重新排序...")
            # 检查是否有缺失的特征
            missing_features = set(expected_features) - set(new_data_df.columns)
            extra_features = set(new_data_df.columns) - set(expected_features)
            
            if missing_features:
                print(f"缺失特征: {missing_features}")
                # 为缺失特征填充0值
                for feature in missing_features:
                    new_data_df[feature] = 0
                    
            if extra_features:
                print(f"额外特征(将被忽略): {extra_features}")
            
            # 按照预期顺序重新排序
            new_data_df = new_data_df[expected_features]
        
        # 预处理
        X_processed = imputer.transform(new_data_df.values)
        X_processed = scaler.transform(X_processed)
        
        # 预测
        predictions = model.predict(X_processed)
        probabilities = model.predict_proba(X_processed) if hasattr(model, 'predict_proba') else None
        
        return predictions, probabilities
        
    except Exception as e:
        print(f"预测失败: {e}")
        import traceback
        traceback.print_exc()
        return None, None

def predict_with_process_history(model_artifacts, process_features_history, max_history=10):
    """
    使用进程的历史features进行预测，考虑时间序列特性
    
    Args:
        model_artifacts: 从load_model返回的模型信息
        process_features_history: 该进程的历史features列表
        max_history: 最大使用的历史记录数量
        
    Returns:
        predictions: 预测结果
        probabilities: 预测概率（如果是分类问题）
    """
    try:
        if model_artifacts is None:
            print("模型未加载，无法进行预测")
            return None, None
            
        if not process_features_history or len(process_features_history) == 0:
            print("没有历史features数据")
            return None, None
        
        # 使用最近的历史记录进行预测
        recent_history = process_features_history[-max_history:] if len(process_features_history) > max_history else process_features_history
        
        # 对于回归模型，我们可以使用所有历史数据来增强预测
        # 这里可以添加时间序列特征，比如趋势、移动平均等
        enhanced_features = []
        
        for i, features in enumerate(recent_history):
            # 为每个特征添加时间序列信息
            enhanced_feature = features.copy()
            
            # 添加时间位置信息（在历史中的相对位置）
            enhanced_feature['time_position'] = i / len(recent_history)
            
            # 如果有多个历史记录，添加趋势信息
            if i > 0:
                prev_features = recent_history[i-1]
                # 计算一些关键特征的变化率
                if 'total_alloc' in features and 'total_alloc' in prev_features:
                    alloc_change = features['total_alloc'] - prev_features['total_alloc']
                    enhanced_feature['alloc_trend'] = alloc_change
                else:
                    enhanced_feature['alloc_trend'] = 0
                
                if 'max_alloc_size' in features and 'max_alloc_size' in prev_features:
                    size_change = features['max_alloc_size'] - prev_features['max_alloc_size']
                    enhanced_feature['size_trend'] = size_change
                else:
                    enhanced_feature['size_trend'] = 0
            else:
                enhanced_feature['alloc_trend'] = 0
                enhanced_feature['size_trend'] = 0
            
            enhanced_features.append(enhanced_feature)
        
        # 使用增强后的特征进行预测
        predictions, probabilities = predict_with_model(model_artifacts, enhanced_features)
        
        return predictions, probabilities
        
    except Exception as e:
        print(f"基于历史的预测失败: {e}")
        import traceback
        traceback.print_exc()
        return None, None
