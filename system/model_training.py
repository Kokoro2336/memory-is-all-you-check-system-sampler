"""
model_training.py

To train a machine learning model.
"""
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report
from sklearn.model_selection import GridSearchCV
import matplotlib.pyplot as plt
import pandas as pd
import joblib
import pickle

def model_training(features, target=None, use_binary_classification=None, leak_threshold=0.1, auto_mode=False):
    # 如果没有提供target，则从features中的recycle_ratio计算
    if target is None:
        if 'recycle_ratio' not in features.columns:
            raise ValueError("features中必须包含'recycle_ratio'列，或者提供target参数")
        
        # 计算泄漏率作为标签：1 - recycle_ratio
        y = 1 - features['recycle_ratio'].values
        
        # 从特征中移除recycle_ratio，避免数据泄漏
        X = features.drop('recycle_ratio', axis=1).values
        feature_names = features.drop('recycle_ratio', axis=1).columns
    else:
        # 使用提供的target
        X = features.values  # 特征矩阵
        y = target.values    # 目标变量
        feature_names = features.columns

    # 检查数据形状
    print(f"特征矩阵形状: {X.shape}")
    print(f"目标变量形状: {y.shape}")
    
    # 检查是否有缺失值
    missing_features = pd.isna(X).sum().sum()
    missing_target = pd.isna(y).sum()
    print(f"特征矩阵缺失值: {missing_features}")
    print(f"目标变量缺失值: {missing_target}")
    
    # 检查数据质量
    if X.shape[0] < 100:
        print("警告: 样本数量较少 (<100)，可能影响模型性能")
    if missing_features > X.shape[0] * X.shape[1] * 0.1:
        print("警告: 缺失值比例较高 (>10%)，建议检查数据质量")
    
    # 显示目标变量的统计信息
    print(f"目标变量统计信息:")
    print(f"  最小值: {y.min():.4f}")
    print(f"  最大值: {y.max():.4f}")
    print(f"  平均值: {y.mean():.4f}")
    print(f"  标准差: {y.std():.4f}")
    
    # 如果要转换为二分类问题，可以设置阈值
    y_binary = (y > leak_threshold).astype(int)
    print(f"二分类标签分布 (阈值={leak_threshold}):")
    print(f"  正常(0): {(y_binary == 0).sum()}")
    print(f"  泄漏(1): {(y_binary == 1).sum()}")
    
    # 选择使用连续值还是二分类
    if use_binary_classification is None:
        if auto_mode:
            # 自动模式：如果类别不平衡严重，使用二分类
            imbalance_ratio = min((y_binary == 0).sum(), (y_binary == 1).sum()) / len(y_binary)
            use_binary = imbalance_ratio < 0.1  # 如果少数类占比小于10%，使用二分类
            print(f"自动模式：类别不平衡比例={imbalance_ratio:.3f}, 使用{'二分类' if use_binary else '连续值'}标签")
        else:
            use_binary = input("使用二分类标签? (y/n): ").lower().strip() == 'y'
    else:
        use_binary = use_binary_classification
        
    if use_binary:
        y = y_binary
        print("使用二分类标签进行训练")
    else:
        print("使用连续值标签进行训练")
    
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
    print(f"验证集大小: {X_val.shape}")
    print(f"测试集大小: {X_test.shape}")

    # 初始化模型
    model = RandomForestClassifier(
        n_estimators=100,
        max_depth=5,
        random_state=42,
        class_weight='balanced'  # 处理类别不平衡
    )

    # 训练模型
    model.fit(X_train, y_train)

    # 在验证集上评估
    val_preds = model.predict(X_val)
    val_probs = model.predict_proba(X_val)[:, 1]  # 正类概率

    print("\n验证集性能评估:")
    print(f"准确率: {accuracy_score(y_val, val_preds):.4f}")
    print(f"F1分数: {f1_score(y_val, val_preds):.4f}")
    print("混淆矩阵:")
    print(confusion_matrix(y_val, val_preds))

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
        estimator=RandomForestClassifier(random_state=42, class_weight='balanced'),
        param_grid=param_grid,
        scoring='f1',  # 根据需求选择评估指标
        cv=5,           # 5折交叉验证
        n_jobs=-1,      # 使用所有CPU核心
        verbose=1
    )

    # 执行网格搜索
    grid_search.fit(X_train, y_train)

    # 输出最佳参数
    print("最佳参数组合:", grid_search.best_params_)
    print("最佳验证分数:", grid_search.best_score_)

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
            plt.savefig('feature_importance.png', dpi=300, bbox_inches='tight')
            print("特征重要性图已保存为 'feature_importance.png'")
            plt.close()
    except Exception as e:
        print(f"特征重要性可视化失败: {e}")

    # 在测试集上评估最终模型
    test_preds = best_model.predict(X_test)
    test_probs = best_model.predict_proba(X_test)[:, 1]

    print("\n最终模型在测试集上的表现:")
    print(f"准确率: {accuracy_score(y_test, test_preds):.4f}")
    print(f"F1分数: {f1_score(y_test, test_preds):.4f}")
    print("分类报告:")
    print(classification_report(y_test, test_preds))
    print("混淆矩阵:")
    print(confusion_matrix(y_test, test_preds))

    # ROC曲线 - 只对二分类问题绘制
    if len(set(y_test)) == 2:  # 二分类问题
        from sklearn.metrics import roc_curve, auc

        fpr, tpr, thresholds = roc_curve(y_test, test_probs)
        roc_auc = auc(fpr, tpr)

        try:
            plt.figure(figsize=(8, 6))
            plt.plot(fpr, tpr, color='darkorange', lw=2, label=f'ROC curve (AUC = {roc_auc:.3f})')
            plt.plot([0, 1], [0, 1], color='navy', lw=2, linestyle='--', label='Random Classifier')
            plt.xlim([0.0, 1.0])
            plt.ylim([0.0, 1.05])
            plt.xlabel('False Positive Rate')
            plt.ylabel('True Positive Rate')
            plt.title('Receiver Operating Characteristic (ROC) Curve')
            plt.legend(loc="lower right")
            plt.grid(True, alpha=0.3)
            
            if not auto_mode:
                plt.show()
            else:
                plt.savefig('roc_curve.png', dpi=300, bbox_inches='tight')
                print("ROC曲线已保存为 'roc_curve.png'")
                plt.close()
        except Exception as e:
            print(f"ROC曲线绘制失败: {e}")
    else:
        print("多分类问题，跳过ROC曲线绘制")
        roc_auc = None

    # model_dump - 保存模型和相关信息
    try:
        # 保存模型
        joblib.dump(best_model, 'final_model.pkl')

        # 同时保存特征工程信息
        model_artifacts = {
            'model': best_model,
            'feature_names': feature_names.tolist(),
            'imputer': imputer,  # 缺失值处理器
            'scaler': scaler,   # 标准化器
            'leak_threshold': leak_threshold,
            'use_binary': use_binary,
            'version': '1.0',
            'training_params': {
                'auto_mode': auto_mode,
                'train_size': X_train.shape[0],
                'n_features': X_train.shape[1],
                'best_params': grid_search.best_params_
            },
            'metrics': {
                'accuracy': accuracy_score(y_test, test_preds),
                'f1_score': f1_score(y_test, test_preds),
                'roc_auc': roc_auc if roc_auc is not None else 'N/A'
            }
        }

        with open('model_artifacts.pkl', 'wb') as f:
            pickle.dump(model_artifacts, f)
        
        print("\n模型保存成功:")
        print("- 主模型: 'final_model.pkl'")
        print("- 完整信息: 'model_artifacts.pkl'")
        if auto_mode:
            print("- 特征重要性图: 'feature_importance.png'")
            if roc_auc is not None:
                print("- ROC曲线: 'roc_curve.png'")
        
    except Exception as e:
        print(f"模型保存失败: {e}")
        return best_model, None
    
    return best_model, model_artifacts

def load_model(model_path='model_artifacts.pkl'):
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
        new_data: 新的特征数据 (pandas DataFrame)
        
    Returns:
        predictions: 预测结果
        probabilities: 预测概率（如果是分类问题）
    """
    try:
        model = model_artifacts['model']
        imputer = model_artifacts['imputer']
        scaler = model_artifacts['scaler']
        
        # 确保特征顺序正确
        expected_features = model_artifacts['feature_names']
        if list(new_data.columns) != expected_features:
            print("警告: 特征顺序或名称不匹配，尝试重新排序...")
            new_data = new_data[expected_features]
        
        # 预处理
        X_processed = imputer.transform(new_data.values)
        X_processed = scaler.transform(X_processed)
        
        # 预测
        predictions = model.predict(X_processed)
        probabilities = model.predict_proba(X_processed) if hasattr(model, 'predict_proba') else None
        
        return predictions, probabilities
        
    except Exception as e:
        print(f"预测失败: {e}")
        return None, None

# 示例使用函数
def example_usage():
    """
    展示如何使用模型训练和预测功能
    """
    print("模型训练和预测示例:")
    print("1. 训练模型:")
    print("   model, artifacts = model_training(features, auto_mode=True)")
    print()
    print("2. 加载模型:")
    print("   artifacts = load_model('model_artifacts.pkl')")
    print()
    print("3. 进行预测:")
    print("   predictions, probs = predict_with_model(artifacts, new_data)")

if __name__ == "__main__":
    example_usage()
