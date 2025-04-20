#pragma once
#include <unordered_map>

template <typename Key, typename Value>
class BindMap {
   private:
    std::unordered_map<Key, Value> map_;

   public:
    void bind(const Key& key, const Value& value) { map_[key] = value; }

    Value lookup(const Key& key) {
        auto it = map_.find(key);
        if (it != map_.end()) {
            return it->second;
        }
        return Value();
    }

    void unbind(const Key& key) {
        auto it = map_.find(key);
        if (it != map_.end()) {
            map_.erase(it);
        }
    }

    void clear() { map_.clear(); }
};