// DnsFilter against real files in /data/misc/dns_filter, as system_server leaves them there.
#include "DnsFilter.h"

#include <arpa/nameser.h>
#include <stdio.h>
#include <unistd.h>

#include <algorithm>
#include <fstream>
#include <thread>

#include <gtest/gtest.h>
#include <openssl/sha.h>

namespace android::net {
namespace {

using enum DnsFilterVerdict;

constexpr uid_t kApp = 10123;
const std::string kDir = "/data/misc/dns_filter/";

template <typename T>
void put(std::string* out, T v) {
    for (size_t i = 0; i < sizeof(T); i++) out->push_back(static_cast<char>(v >> (8 * i)));
}

std::string build(bool enabled, const std::vector<std::string>& block) {
    std::vector<uint64_t> hashes;
    for (const auto& name : block) hashes.push_back(dnsFilterHash(name));
    std::sort(hashes.begin(), hashes.end());

    std::string out = "DNSFLT01";
    put<uint32_t>(&out, enabled);
    put<uint32_t>(&out, hashes.size());
    put<uint32_t>(&out, 0);
    put<uint32_t>(&out, 0);
    put<uint64_t>(&out, 1);
    for (uint64_t h : hashes) put(&out, h);
    unsigned char digest[SHA256_DIGEST_LENGTH];
    SHA256(reinterpret_cast<const unsigned char*>(out.data()), out.size(), digest);
    out.append(reinterpret_cast<const char*>(digest), sizeof(digest));
    return out;
}

void replace(const std::string& name, const std::string& data) {
    std::ofstream(kDir + name + ".tmp", std::ios::binary) << data;
    ASSERT_EQ(0, rename((kDir + name + ".tmp").c_str(), (kDir + name).c_str()));
}

// Longer than DnsFilter's interval between checks.
void waitForReload() {
    std::this_thread::sleep_for(std::chrono::milliseconds(1100));
}

std::vector<uint8_t> query(const std::string& name) {
    std::vector<uint8_t> out = {0, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0};
    size_t start = 0;
    while (start <= name.size()) {
        const size_t dot = std::min(name.find('.', start), name.size());
        out.push_back(dot - start);
        out.insert(out.end(), name.begin() + start, name.begin() + dot);
        start = dot + 1;
    }
    out.insert(out.end(), {0, 0, ns_t_a, 0, ns_c_in});
    return out;
}

// The query answered with "<name> CNAME <target>".
std::vector<uint8_t> cnameAnswer(const std::string& name, const std::string& target) {
    std::vector<uint8_t> out = query(name);
    out[7] = 1;
    const std::vector<uint8_t> other = query(target);
    const std::vector<uint8_t> rdata(other.begin() + NS_HFIXEDSZ, other.end() - NS_QFIXEDSZ);
    out.insert(out.end(), {0xc0, NS_HFIXEDSZ, 0, ns_t_cname, 0, ns_c_in, 0, 0, 0, 60, 0});
    out.push_back(rdata.size());
    out.insert(out.end(), rdata.begin(), rdata.end());
    return out;
}

DnsFilterVerdict check(const std::string& name) {
    return DnsFilter::getInstance().checkQuery(kApp, query(name));
}

std::string dump(bool verbose) {
    netdutils::DumpWriter dw;
    DnsFilter::getInstance().dump(dw, verbose);
    return dw.text;
}

bool contains(const std::string& text, const std::string& part) {
    return text.find(part) != std::string::npos;
}

}  // namespace

// One test, in order: DnsFilter is one object for the life of the process.
TEST(DnsFilterFilesTest, Lifecycle) {
    for (const char* name : {"rules", "list"}) unlink((kDir + name).c_str());

    EXPECT_EQ(kAllowed, check("ads.com")) << "no files: off";
    EXPECT_TRUE(contains(dump(false), "DnsFilter: off"));

    replace("list", build(true, {"ads.com"}));
    waitForReload();
    EXPECT_EQ(kAllowed, check("ads.com")) << "a list alone must not turn the filter on";

    replace("rules", build(true, {"mine.com"}));
    waitForReload();
    EXPECT_EQ(kBlocked, check("ads.com"));
    EXPECT_EQ(kBlocked, check("x.ads.com"));
    EXPECT_EQ(kBlocked, check("mine.com"));
    EXPECT_EQ(kNone, check("example.com"));

    DnsFilter& filter = DnsFilter::getInstance();
    EXPECT_TRUE(filter.isAnswerBlocked(kApp, query("www.shop.com"),
                                       cnameAnswer("www.shop.com", "t.ads.com")));
    EXPECT_FALSE(filter.isAnswerBlocked(kApp, query("www.shop.com"),
                                        cnameAnswer("www.shop.com", "cdn.com")));

    replace("list", build(true, {"other.com"}));
    waitForReload();
    EXPECT_EQ(kNone, check("ads.com"));
    EXPECT_EQ(kBlocked, check("other.com"));

    std::string damaged = build(true, {"damaged.com"});
    damaged.back() ^= 1;
    replace("list", damaged);
    waitForReload();
    EXPECT_EQ(kBlocked, check("other.com")) << "the last good list stays";
    EXPECT_EQ(kNone, check("damaged.com"));
    EXPECT_TRUE(contains(dump(false), "list error: checksum mismatch"));

    replace("list", build(true, {"good.com"}));
    waitForReload();
    EXPECT_EQ(kBlocked, check("good.com"));
    EXPECT_FALSE(contains(dump(false), "error"));

    // The app reads the status right after it replaced the list, often within the interval.
    waitForReload();
    check("example.com");
    replace("list", build(true, {"good.com", "two.com"}));
    EXPECT_TRUE(contains(dump(false), "list: block=2")) << "a dump must not show the old list";

    const std::string log = dump(true);
    EXPECT_TRUE(contains(log, " 10123 1 www.shop.com t.ads.com\n")) << log;
    EXPECT_TRUE(contains(log, " 10123 2 other.com -\n")) << log;
    EXPECT_FALSE(contains(dump(false), "other.com")) << "no names in bug reports";

    // The log is bounded in entries and, for long names, in size.
    const std::string label(60, 'x');
    for (int i = 0; i < 300; i++) {
        check("n" + std::to_string(i) + "." + label + "." + label + "." + label + ".good.com");
    }
    const std::string full = dump(true);
    EXPECT_LE(std::count(full.begin(), full.end(), '\n'), 110);
    EXPECT_LT(full.size(), 48u * 1024);
    EXPECT_TRUE(contains(full, " n299."));

    replace("rules", build(false, {"mine.com"}));
    waitForReload();
    EXPECT_EQ(kAllowed, check("good.com"));

    unlink((kDir + "rules").c_str());
    waitForReload();
    EXPECT_EQ(kAllowed, check("mine.com"));
}

TEST(DnsFilterFilesTest, ManyThreads) {
    replace("rules", build(true, {"ads.com"}));
    waitForReload();
    std::vector<std::thread> threads;
    for (int t = 0; t < 8; t++) {
        threads.emplace_back([t] {
            for (int i = 0; i < 20000; i++) {
                EXPECT_EQ(kBlocked, check("a.ads.com"));
                if (t == 0 && i % 2000 == 0) replace("rules", build(true, {"ads.com"}));
                if (t == 1 && i % 2000 == 0) dump(true);
            }
        });
    }
    for (auto& thread : threads) thread.join();
}

}  // namespace android::net
