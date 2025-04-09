// 让容器中的每个元素乘以一个标量
template <typename Container, typename T> void scale(Container &c, T factor) {
  for (auto &x : c) {
    x *= factor;
  }
}

// 两个相同类型的容器进行笛卡尔运算
template <typename Container, typename BinaryOperation>
Container cartesian_product(Container &c1, Container &c2, BinaryOperation op) {
  Container result;
  for (const auto &x : c1) {
    for (const auto &y : c2) {
      result.insert(op(x, y));
    }
  }
  return result;
}