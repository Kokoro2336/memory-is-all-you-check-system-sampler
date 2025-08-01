#pragma once
#include <unordered_map>

// ValuePtr must be a pointer type
template <typename Key, typename ValuePtr>
class BindMap {
   private:
    std::unordered_map<Key, ValuePtr> map_;

   public:
    void bind(const Key& key, const ValuePtr& value) { map_[key] = value; }

    ValuePtr lookup(const Key& key) {
        auto it = map_.find(key);
        if (it != map_.end()) {
            return it->second;
        }
        return nullptr;
    }

    void unbind(const Key& key) {
        auto it = map_.find(key);
        if (it != map_.end()) {
            map_.erase(it);
        }
    }

    void clear() { map_.clear(); }

    auto& getMap() { return map_; }

    void merge(const BindMap& other) {
        map_.insert(other.map_.begin(), other.map_.end());
    }

    std::size_t size() const { return map_.size(); }
};