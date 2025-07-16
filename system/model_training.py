"""
model_training.py

To train a machine learning model.
"""
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, confusion_matrix, classification_report
from sklearn.model_selection import GridSearchCV
import matplotlib.pyplot as plt
import pandas as pd
import joblib
import pickle

def model_training(features, target=None):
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
    print(f"特征矩阵缺失值: {pd.isna(X).sum().sum()}")
    print(f"目标变量缺失值: {pd.isna(y).sum()}")
    
    # 显示目标变量的统计信息
    print(f"目标变量统计信息:")
    print(f"  最小值: {y.min():.4f}")
    print(f"  最大值: {y.max():.4f}")
    print(f"  平均值: {y.mean():.4f}")
    print(f"  标准差: {y.std():.4f}")
    
    # 如果要转换为二分类问题，可以设置阈值
    # 例如：泄漏率 > 0.1 认为有问题
    leak_threshold = 0.1
    y_binary = (y > leak_threshold).astype(int)
    print(f"二分类标签分布 (阈值={leak_threshold}):")
    print(f"  正常(0): {(y_binary == 0).sum()}")
    print(f"  泄漏(1): {(y_binary == 1).sum()}")
    
    # 选择使用连续值还是二分类
    use_binary = input("使用二分类标签? (y/n): ").lower().strip() == 'y'
    if use_binary:
        y = y_binary
        print("使用二分类标签进行训练")
    
    # 处理缺失值
    from sklearn.impute import SimpleImputer
    imputer = SimpleImputer(strategy='mean')
    X = imputer.fit_transform(X)
    
    # 特征标准化
    from sklearn.preprocessing import StandardScaler
    scaler = StandardScaler()
    X = scaler.fit_transform(X)

    # 首先分割出测试集（保持数据纯净）
    X_temp, X_test, y_temp, y_test = train_test_split(
        X, y, test_size=0.15, random_state=42, stratify=y
    )

    # 然后分割训练集和验证集
    X_train, X_val, y_train, y_val = train_test_split(
        X_temp, y_temp, test_size=0.2, random_state=42, stratify=y_temp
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

    # 定义参数网格
    param_grid = {
        'n_estimators': [50, 100, 200],
        'max_depth': [3, 5, 7, None],
        'min_samples_split': [2, 5, 10],
        'min_samples_leaf': [1, 2, 4],
        'max_features': ['sqrt', 'log2']
    }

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
    feature_names = features.columns  # 假设有特征名称

    # 创建DataFrame展示重要性
    importance_df = pd.DataFrame({
        'Feature': feature_names,
        'Importance': feature_importances
    }).sort_values('Importance', ascending=False)

    # 可视化
    plt.figure(figsize=(12, 8))
    plt.barh(importance_df['Feature'][:20], importance_df['Importance'][:20])
    plt.title('Top 20 Important Features')
    plt.xlabel('Importance Score')
    plt.ylabel('Feature')
    plt.gca().invert_yaxis()  # 最重要的特征在顶部
    plt.show()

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

    # ROC曲线
    from sklearn.metrics import roc_curve, auc

    fpr, tpr, thresholds = roc_curve(y_test, test_probs)
    roc_auc = auc(fpr, tpr)

    plt.figure()
    plt.plot(fpr, tpr, color='darkorange', lw=2, label=f'ROC curve (area = {roc_auc:.2f})')
    plt.plot([0, 1], [0, 1], color='navy', lw=2, linestyle='--')
    plt.xlim([0.0, 1.0])
    plt.ylim([0.0, 1.05])
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title('Receiver Operating Characteristic')
    plt.legend(loc="lower right")
    plt.show()

    # model_dump
    # 保存模型
    joblib.dump(best_model, 'final_model.pkl')

    # 同时保存特征工程信息
    model_artifacts = {
        'model': best_model,
        'feature_names': feature_names.tolist(),
        'imputer': imputer,  # 缺失值处理器
        'scaler': scaler,   # 标准化器
        'version': '1.0',
        'metrics': {
            'accuracy': accuracy_score(y_test, test_preds),
            'f1_score': f1_score(y_test, test_preds),
            'roc_auc': roc_auc
        }
    }

    with open('model_artifacts.pkl', 'wb') as f:
        pickle.dump(model_artifacts, f)
    
    print("模型已保存到 'final_model.pkl' 和 'model_artifacts.pkl'")
    
    return best_model, model_artifacts
