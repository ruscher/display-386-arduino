#pragma once
#include <cstring>
struct EepromFalsa {
  unsigned char m[1024]; EepromFalsa() { memset(m, 0xFF, sizeof m); }
  template <class T> void get(int e, T& v) { memcpy((void*)&v, m + e, sizeof v); }
  template <class T> void put(int e, const T& v) { memcpy(m + e, (const void*)&v, sizeof v); }
};
extern EepromFalsa EEPROM;
