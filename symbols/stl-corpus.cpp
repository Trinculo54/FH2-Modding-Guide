// STL code for byte matching against the game: every member of the containers the game is likely to use,
// for element types of common sizes. Compiled with the game's compiler (VS 2012, 17.00.65501).
#include <string>
#include <vector>
#include <deque>
#include <list>
#include <map>
#include <set>
#include <unordered_map>
#include <unordered_set>
#include <algorithm>
#include <functional>
#include <memory>
#include <sstream>

// stand-ins for the game's own types: plain data of a given size
struct Pod4 { int a; };
struct Pod8 { int a, b; };
struct Pod12 { int a, b, c; };
struct Pod16 { int a, b, c, d; };
struct Pod24 { void* a; void* b; void* c; };
struct Pod32 { void* a[4]; };
struct Pod48 { void* a[6]; };
struct Pod64 { void* a[8]; };
// list::remove and list::sort need == and < for every element type
#define CMP(T) inline bool operator<(const T& x, const T& y) { return memcmp(&x, &y, sizeof x) < 0; } \
               inline bool operator==(const T& x, const T& y) { return !memcmp(&x, &y, sizeof x); }
CMP(Pod4) CMP(Pod8) CMP(Pod12) CMP(Pod16) CMP(Pod24) CMP(Pod32) CMP(Pod48) CMP(Pod64)

template class std::basic_string<char>;
template class std::basic_string<wchar_t>;

#define VEC(T) template class std::vector<T>; template class std::deque<T>; template class std::list<T>;
VEC(char) VEC(unsigned char) VEC(short) VEC(int) VEC(unsigned) VEC(float) VEC(double) VEC(long long)
VEC(void*) VEC(const char*) VEC(std::string) VEC(std::wstring)
VEC(Pod4) VEC(Pod8) VEC(Pod12) VEC(Pod16) VEC(Pod24) VEC(Pod32) VEC(Pod48) VEC(Pod64)
VEC(std::shared_ptr<int>)

#define MAP(K, V) template class std::map<K, V>; template class std::unordered_map<K, V>;
MAP(int, int) MAP(int, void*) MAP(unsigned, void*) MAP(unsigned, unsigned) MAP(int, float)
MAP(std::string, int) MAP(std::string, void*) MAP(std::string, std::string) MAP(void*, void*)
MAP(unsigned long long, void*) MAP(int, std::string) MAP(unsigned, Pod16)
template class std::set<int>; template class std::set<unsigned>; template class std::set<void*>;
template class std::set<std::string>; template class std::unordered_set<int>;
template class std::unordered_set<unsigned>; template class std::unordered_set<void*>;

// algorithms and member templates that explicit instantiation doesn't reach
template <class T> void use_algorithms(std::vector<T>& v, T x) {
    std::sort(v.begin(), v.end());
    std::stable_sort(v.begin(), v.end());
    std::lower_bound(v.begin(), v.end(), x);
    std::find(v.begin(), v.end(), x);
    v.insert(v.end(), v.begin(), v.end());
    v.assign(v.begin(), v.end());
    v.emplace_back(x);
}
template void use_algorithms(std::vector<int>&, int);
template void use_algorithms(std::vector<unsigned>&, unsigned);
template void use_algorithms(std::vector<float>&, float);
template void use_algorithms(std::vector<void*>&, void*);
template void use_algorithms(std::vector<std::string>&, std::string);
template void use_algorithms(std::vector<Pod4>&, Pod4);

void use_misc(std::function<void()>& f, std::shared_ptr<int>& p, std::ostringstream& os, const std::string& s) {
    f();
    p = std::make_shared<int>(1);
    os << s << 1 << 1.0f;
    std::string t = s + "x";
    t.find("y");
    t.substr(1);
}
