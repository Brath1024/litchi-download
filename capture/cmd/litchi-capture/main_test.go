package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"
)

const testToken = "0123456789abcdef0123456789abcdef"

func testConfig(upstream string) config {
	return config{
		enable:          true,
		upstream:        upstream,
		token:           testToken,
		maxResource:     1 << 20,
		maxTotal:        4 << 20,
		maxResources:    16,
		maxConcurrent:   4,
		upstreamTimeout: 5 * time.Second,
	}
}

func startTestService(t *testing.T, cfg config) *running {
	t.Helper()
	r, err := startService(cfg)
	if err != nil {
		t.Fatalf("startService: %v", err)
	}
	t.Cleanup(func() {
		_ = r.shutdown()
		_ = os.RemoveAll(r.svc.storeDir)
	})
	return r
}

func controlRequest(t *testing.T, r *running, method, path, token string) (*http.Response, []byte) {
	t.Helper()
	req, err := http.NewRequest(method, fmt.Sprintf("http://127.0.0.1:%d%s", r.controlPort, path), nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	client := &http.Client{Transport: &http.Transport{Proxy: nil}, Timeout: 5 * time.Second}
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("control request: %v", err)
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("read control response: %v", err)
	}
	return resp, body
}

func proxyGet(t *testing.T, r *running, target string) (*http.Response, []byte) {
	t.Helper()
	return proxyGetWithToken(t, r, target, testToken)
}

func proxyGetWithToken(t *testing.T, r *running, target, token string) (*http.Response, []byte) {
	t.Helper()
	proxyURL, err := url.Parse(fmt.Sprintf("http://127.0.0.1:%d", r.dataPort))
	if err != nil {
		t.Fatalf("parse proxy: %v", err)
	}
	client := &http.Client{
		Transport: &http.Transport{Proxy: http.ProxyURL(proxyURL)},
		Timeout:   5 * time.Second,
	}
	req, err := http.NewRequest(http.MethodGet, target, nil)
	if err != nil {
		t.Fatalf("new proxy request: %v", err)
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	resp, err := client.Do(req)
	if err != nil {
		t.Fatalf("proxy GET: %v", err)
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("read proxy response: %v", err)
	}
	return resp, body
}

func TestClassifyContentType(t *testing.T) {
	cases := map[string]string{
		"video/mp4":                     "video",
		"video/webm; codecs=vp9":        "video",
		"audio/mpeg":                    "audio",
		"image/png":                     "image",
		"application/vnd.apple.mpegurl": "playlist",
		"application/x-mpegURL":         "playlist",
		"text/html; charset=utf-8":      "other",
		"application/octet-stream":      "other",
		"":                              "other",
	}
	for input, want := range cases {
		if got := classifyContentType(input); got != want {
			t.Errorf("classifyContentType(%q) = %q, want %q", input, got, want)
		}
	}
}

func TestParseUpstreamAndValidateConfig(t *testing.T) {
	for _, valid := range []string{"http://127.0.0.1:9000", "http://localhost:9000/", "http://[::1]:9000"} {
		if _, err := parseUpstream(valid); err != nil {
			t.Errorf("parseUpstream(%q) unexpected error: %v", valid, err)
		}
	}
	for _, invalid := range []string{
		"",
		"https://127.0.0.1:9000",
		"http://example.com:9000",
		"http://10.0.0.5:9000",
		"http://user:pass@127.0.0.1:9000",
		"http://127.0.0.1:9000/path",
		"http://127.0.0.1:9000/?q=1",
		"http://127.0.0.1",
	} {
		if _, err := parseUpstream(invalid); err == nil {
			t.Errorf("parseUpstream(%q) expected error", invalid)
		}
	}
	disabled := testConfig("http://127.0.0.1:9000")
	disabled.enable = false
	if err := validateConfig(disabled); err == nil || !strings.Contains(err.Error(), "disabled") {
		t.Fatalf("expected disabled error, got %v", err)
	}
	shortToken := testConfig("http://127.0.0.1:9000")
	shortToken.token = "short"
	if err := validateConfig(shortToken); err == nil {
		t.Fatal("expected short token error")
	}
	huge := testConfig("http://127.0.0.1:9000")
	huge.maxResource = hardMaxBytes + 1
	if err := validateConfig(huge); err == nil {
		t.Fatal("expected max resource error")
	}
}

func TestServiceCaptureListDownloadStop(t *testing.T) {
	var seenQuery string
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		switch req.URL.Path {
		case "/clip.mp4":
			seenQuery = req.URL.RawQuery
			w.Header().Set("Content-Type", "video/mp4")
			_, _ = w.Write([]byte("synthetic-mp4-bytes"))
		case "/page.html":
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			_, _ = w.Write([]byte("<html></html>"))
		case "/missing.mp4":
			w.Header().Set("Content-Type", "video/mp4")
			w.WriteHeader(http.StatusNotFound)
			_, _ = w.Write([]byte("not found"))
		default:
			http.NotFound(w, req)
		}
	}))
	defer upstream.Close()
	r := startTestService(t, testConfig(upstream.URL))

	resp, body := proxyGet(t, r, upstream.URL+"/clip.mp4?token=topsecret")
	if resp.StatusCode != http.StatusOK || string(body) != "synthetic-mp4-bytes" {
		t.Fatalf("unexpected proxy response: %d %q", resp.StatusCode, body)
	}
	if seenQuery != "token=topsecret" {
		t.Fatalf("upstream did not receive forwarded query: %q", seenQuery)
	}
	if got := resp.Header.Get("X-Litchi-Capture"); got != "captured" {
		t.Fatalf("X-Litchi-Capture = %q", got)
	}
	resourceID := resp.Header.Get("X-Litchi-Resource-Id")
	if resourceID == "" {
		t.Fatal("missing resource id header")
	}

	// Origin-form request directly to the data port is also restricted to the fixed upstream.
	directClient := &http.Client{Transport: &http.Transport{Proxy: nil}, Timeout: 5 * time.Second}
	directReq, err := http.NewRequest(http.MethodGet, fmt.Sprintf("http://127.0.0.1:%d/clip.mp4?token=othersecret", r.dataPort), nil)
	if err != nil {
		t.Fatalf("new direct GET: %v", err)
	}
	directReq.Header.Set("Authorization", "Bearer "+testToken)
	directResp, err := directClient.Do(directReq)
	if err != nil {
		t.Fatalf("direct GET: %v", err)
	}
	_, _ = io.Copy(io.Discard, directResp.Body)
	directResp.Body.Close()
	if directResp.StatusCode != http.StatusOK {
		t.Fatalf("direct GET status = %d", directResp.StatusCode)
	}

	// Non-media and non-2xx responses are passed through but never listed.
	pageResp, _ := proxyGet(t, r, upstream.URL+"/page.html")
	if pageResp.StatusCode != http.StatusOK || pageResp.Header.Get("X-Litchi-Capture") != "ignored" {
		t.Fatalf("unexpected html response: %d %q", pageResp.StatusCode, pageResp.Header.Get("X-Litchi-Capture"))
	}
	missingResp, _ := proxyGet(t, r, upstream.URL+"/missing.mp4")
	if missingResp.StatusCode != http.StatusNotFound || missingResp.Header.Get("X-Litchi-Capture") != "ignored" {
		t.Fatalf("unexpected 404 response: %d %q", missingResp.StatusCode, missingResp.Header.Get("X-Litchi-Capture"))
	}

	// Control plane requires the session token.
	if resp, _ := controlRequest(t, r, http.MethodGet, "/api/resources", ""); resp.StatusCode != http.StatusUnauthorized {
		t.Fatalf("missing token status = %d", resp.StatusCode)
	}
	if resp, _ := controlRequest(t, r, http.MethodGet, "/api/resources", "wrong-token"); resp.StatusCode != http.StatusUnauthorized {
		t.Fatalf("wrong token status = %d", resp.StatusCode)
	}
	listResp, listBody := controlRequest(t, r, http.MethodGet, "/api/resources", testToken)
	if listResp.StatusCode != http.StatusOK {
		t.Fatalf("list status = %d %s", listResp.StatusCode, listBody)
	}
	if strings.Contains(string(listBody), "topsecret") || strings.Contains(string(listBody), "othersecret") || strings.Contains(string(listBody), "token=") {
		t.Fatalf("resource list leaked query data: %s", listBody)
	}
	var listed struct {
		Resources []resource `json:"resources"`
		Stats     stats      `json:"stats"`
		Limits    limits     `json:"limits"`
	}
	if err := json.Unmarshal(listBody, &listed); err != nil {
		t.Fatalf("decode list: %v", err)
	}
	if len(listed.Resources) != 2 {
		t.Fatalf("expected 2 captured resources, got %d", len(listed.Resources))
	}
	first := listed.Resources[0]
	sum := sha256.Sum256([]byte("synthetic-mp4-bytes"))
	if first.ID != resourceID || first.Path != "/clip.mp4" || first.Kind != "video" ||
		first.ContentType != "video/mp4" || first.SizeBytes != len("synthetic-mp4-bytes") ||
		first.SHA256 != hex.EncodeToString(sum[:]) {
		t.Fatalf("unexpected resource record: %+v", first)
	}
	if listed.Stats.Captured != 2 || listed.Stats.Ignored != 1 || listed.Stats.Rejected != 1 || listed.Stats.TotalBytes != int64(2*len("synthetic-mp4-bytes")) {
		t.Fatalf("unexpected stats: %+v", listed.Stats)
	}
	if listed.Limits.MaxResourceBytes != 1<<20 || listed.Limits.MaxConcurrent != 4 {
		t.Fatalf("unexpected limits: %+v", listed.Limits)
	}

	contentResp, contentBody := controlRequest(t, r, http.MethodGet, "/api/resources/"+resourceID+"/content", testToken)
	if contentResp.StatusCode != http.StatusOK || string(contentBody) != "synthetic-mp4-bytes" {
		t.Fatalf("unexpected content response: %d %q", contentResp.StatusCode, contentBody)
	}
	if got := contentResp.Header.Get("Content-Type"); got != "video/mp4" {
		t.Fatalf("content type = %q", got)
	}
	if resp, _ := controlRequest(t, r, http.MethodGet, "/api/resources/doesnotexist", testToken); resp.StatusCode != http.StatusNotFound {
		t.Fatalf("unknown resource status = %d", resp.StatusCode)
	}
	if resp, _ := controlRequest(t, r, http.MethodGet, "/health", testToken); resp.StatusCode != http.StatusOK {
		t.Fatalf("health status = %d", resp.StatusCode)
	}

	// Negative data-plane checks: auth, Host/Origin, external target, CONNECT, traversal, non-GET.
	if resp, _ := proxyGetWithToken(t, r, upstream.URL+"/clip.mp4", ""); resp.StatusCode != http.StatusUnauthorized {
		t.Fatalf("data missing token status = %d", resp.StatusCode)
	}
	if resp, _ := proxyGetWithToken(t, r, upstream.URL+"/clip.mp4", "wrong-token"); resp.StatusCode != http.StatusUnauthorized {
		t.Fatalf("data wrong token status = %d", resp.StatusCode)
	}
	if resp, _ := proxyGet(t, r, "http://example.invalid/escape.mp4"); resp.StatusCode != http.StatusForbidden {
		t.Fatalf("external target status = %d", resp.StatusCode)
	}
	dataAuthority := fmt.Sprintf("127.0.0.1:%d", r.dataPort)
	rawExchange := func(request string) string {
		conn, err := net.DialTimeout("tcp", dataAuthority, 2*time.Second)
		if err != nil {
			t.Fatalf("dial data port: %v", err)
		}
		defer conn.Close()
		_ = conn.SetDeadline(time.Now().Add(3 * time.Second))
		if _, err := conn.Write([]byte(request)); err != nil {
			t.Fatalf("write raw request: %v", err)
		}
		reply, _ := io.ReadAll(conn)
		return string(reply)
	}
	authHeader := "Authorization: Bearer " + testToken + "\r\n"
	if reply := rawExchange("GET /clip.mp4 HTTP/1.1\r\nHost: " + dataAuthority + "\r\nConnection: close\r\n\r\n"); !strings.Contains(reply, "401") {
		t.Fatalf("missing data token not rejected: %q", reply)
	}
	if reply := rawExchange("GET /clip.mp4 HTTP/1.1\r\nHost: evil.example\r\n" + authHeader + "Connection: close\r\n\r\n"); !strings.Contains(reply, "403") || !strings.Contains(reply, "host_not_allowed") {
		t.Fatalf("bad data Host not rejected: %q", reply)
	}
	if reply := rawExchange("GET /clip.mp4 HTTP/1.1\r\nHost: " + dataAuthority + "\r\nOrigin: http://evil.example\r\n" + authHeader + "Connection: close\r\n\r\n"); !strings.Contains(reply, "403") || !strings.Contains(reply, "origin_not_allowed") {
		t.Fatalf("bad data Origin not rejected: %q", reply)
	}
	if reply := rawExchange("CONNECT example.com:443 HTTP/1.1\r\nHost: " + dataAuthority + "\r\n" + authHeader + "Connection: close\r\n\r\n"); !strings.Contains(reply, "405") {
		t.Fatalf("CONNECT not rejected: %q", reply)
	}
	if reply := rawExchange("GET /../secret HTTP/1.1\r\nHost: " + dataAuthority + "\r\n" + authHeader + "Connection: close\r\n\r\n"); !strings.Contains(reply, "403") {
		t.Fatalf("traversal not rejected: %q", reply)
	}
	if reply := rawExchange("POST /clip.mp4 HTTP/1.1\r\nHost: " + dataAuthority + "\r\n" + authHeader + "Content-Length: 0\r\nConnection: close\r\n\r\n"); !strings.Contains(reply, "405") {
		t.Fatalf("POST not rejected: %q", reply)
	}

	storeDir := r.svc.storeDir
	if _, err := os.Stat(storeDir); err != nil {
		t.Fatalf("store dir missing before shutdown: %v", err)
	}
	shutdownResp, shutdownBody := controlRequest(t, r, http.MethodPost, "/api/shutdown", testToken)
	if shutdownResp.StatusCode != http.StatusOK || !strings.Contains(string(shutdownBody), "stopping") {
		t.Fatalf("shutdown response: %d %q", shutdownResp.StatusCode, shutdownBody)
	}
	select {
	case <-r.svc.shutdownCh:
	case <-time.After(2 * time.Second):
		t.Fatal("shutdown handler did not signal shutdown")
	}
	if err := r.shutdown(); err != nil {
		t.Fatalf("shutdown: %v", err)
	}
	if _, err := os.Stat(storeDir); !os.IsNotExist(err) {
		t.Fatalf("store dir still present after shutdown: %v", err)
	}
	for _, port := range []int{r.controlPort, r.dataPort} {
		conn, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 300*time.Millisecond)
		if err == nil {
			conn.Close()
			t.Fatalf("port %d still accepting connections after shutdown", port)
		}
	}
}

func TestResourceLimits(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		w.Header().Set("Content-Type", "video/mp4")
		switch req.URL.Path {
		case "/big.mp4":
			_, _ = w.Write(bytes.Repeat([]byte("x"), 20))
		default:
			_, _ = w.Write([]byte("12345"))
		}
	}))
	defer upstream.Close()
	cfg := testConfig(upstream.URL)
	cfg.maxResource = 10
	cfg.maxTotal = 12
	cfg.maxResources = 3
	r := startTestService(t, cfg)

	if resp, _ := proxyGet(t, r, upstream.URL+"/big.mp4"); resp.StatusCode != http.StatusRequestEntityTooLarge {
		t.Fatalf("oversized status = %d", resp.StatusCode)
	}
	for _, name := range []string{"/a.mp4", "/b.mp4", "/c.mp4"} {
		resp, _ := proxyGet(t, r, upstream.URL+name)
		switch name {
		case "/a.mp4", "/b.mp4":
			if resp.StatusCode != http.StatusOK || resp.Header.Get("X-Litchi-Capture") != "captured" {
				t.Fatalf("%s status = %d capture=%q", name, resp.StatusCode, resp.Header.Get("X-Litchi-Capture"))
			}
		case "/c.mp4":
			if resp.StatusCode != http.StatusTooManyRequests {
				t.Fatalf("%s status = %d, want 429", name, resp.StatusCode)
			}
		}
	}
	_, listBody := controlRequest(t, r, http.MethodGet, "/api/resources", testToken)
	var listed struct {
		Resources []resource `json:"resources"`
		Stats     stats      `json:"stats"`
	}
	if err := json.Unmarshal(listBody, &listed); err != nil {
		t.Fatalf("decode list: %v", err)
	}
	if len(listed.Resources) != 2 || listed.Stats.Rejected != 2 || listed.Stats.TotalBytes != 10 {
		t.Fatalf("unexpected limit outcome: %+v %+v", listed.Resources, listed.Stats)
	}
}

func TestConcurrencyLimit(t *testing.T) {
	entered := make(chan struct{}, 1)
	release := make(chan struct{})
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.URL.Path == "/slow.mp4" {
			entered <- struct{}{}
			<-release
		}
		w.Header().Set("Content-Type", "video/mp4")
		_, _ = w.Write([]byte("12345"))
	}))
	defer upstream.Close()
	cfg := testConfig(upstream.URL)
	cfg.maxConcurrent = 1
	r := startTestService(t, cfg)

	done := make(chan int, 1)
	go func() {
		resp, _ := proxyGet(t, r, upstream.URL+"/slow.mp4")
		done <- resp.StatusCode
	}()
	select {
	case <-entered:
	case <-time.After(2 * time.Second):
		t.Fatal("first request did not reach upstream")
	}
	if resp, _ := proxyGet(t, r, upstream.URL+"/fast.mp4"); resp.StatusCode != http.StatusServiceUnavailable {
		t.Fatalf("concurrent request status = %d, want 503", resp.StatusCode)
	}
	close(release)
	select {
	case status := <-done:
		if status != http.StatusOK {
			t.Fatalf("first request status = %d", status)
		}
	case <-time.After(2 * time.Second):
		t.Fatal("first request did not finish")
	}
}
