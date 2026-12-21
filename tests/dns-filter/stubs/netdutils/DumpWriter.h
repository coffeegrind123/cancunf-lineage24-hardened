// What DnsFilter.cpp uses of system/netd's netdutils, for the CI check.
#pragma once

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>

#include <string>

namespace android::netdutils {

class DumpWriter {
  public:
    void incIndent() { mIndent += 2; }
    void decIndent() { mIndent -= 2; }

    [[gnu::format(printf, 2, 3)]] void println(const char* fmt, ...) {
        char* line = nullptr;
        va_list ap;
        va_start(ap, fmt);
        if (vasprintf(&line, fmt, ap) >= 0) text += std::string(mIndent, ' ') + line + "\n";
        va_end(ap);
        free(line);
    }

    std::string text;

  private:
    int mIndent = 0;
};

struct ScopedIndent {
    explicit ScopedIndent(DumpWriter& dw) : mDw(dw) { mDw.incIndent(); }
    ~ScopedIndent() { mDw.decIndent(); }

  private:
    DumpWriter& mDw;
};

}  // namespace android::netdutils
