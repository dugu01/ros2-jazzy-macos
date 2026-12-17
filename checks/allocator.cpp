#include <cassert>
#include <cstdint>
#include <cstring>
#include "tlsf_cpp/tlsf.hpp"
int main() {
  tlsf_heap_allocator<uint64_t> pool;
  auto raw = pool.memory_pool;
  for (int round=0; round<100; ++round) {
    auto p = pool.allocate(128);
    assert(reinterpret_cast<uintptr_t>(p)%alignof(uint64_t)==0);
    for (unsigned i=0;i<128;++i) p[i]=i;
    auto q=static_cast<uint64_t*>(realloc_ex(p,2048,raw));
    assert(q);
    for (unsigned i=0;i<128;++i) assert(q[i]==i);
    pool.deallocate(q,256);
  }
  auto p=calloc_ex(100,1,raw);
  assert(p);
  for(int i=0;i<100;++i) assert(static_cast<char*>(p)[i]==0);
  free_ex(p,raw);
  assert(!malloc_ex(2*1024*1024,raw));
  return 0;
}
