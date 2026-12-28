// litchi-capture: headless loopback capture service (P3).
// It only proxies GET requests to a fixed, explicitly configured loopback
// HTTP upstream and lists media responses by Content-Type. No TLS
// interception, no CA, no system proxy changes, no generic forwarding.
package main

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"mime"
	"net"
	"net/http"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
)

const (
	version      = "0.3.0"
	stage        = "P3-loopback-capture"
	serviceName  = "litchi-capture"
	maxPathLen   = 2048
	maxQueryLen  = 1024
	minTokenLen  = 32
	hardMaxBytes = 64 << 20
	hardMaxTotal = 256 << 20
	hardMaxRes   = 1024
	hardMaxConc  = 16
	hardMaxWait  = 60 * time.Second
)

type config struct {
	enable          bool
	upstream        string
	controlPort     int
	dataPort        int
	token           string
	maxResource     int64
	maxTotal        int64
	maxResources    int
	maxConcurrent   int
	upstreamTimeout time.Duration
}

type resource struct {
	ID          string `json:"id"`
	Path        string `json:"path"`
	Kind        string `json:"kind"`
	ContentType string `json:"contentType"`
	SizeBytes   int    `json:"sizeBytes"`
	SHA256      string `json:"sha256"`
	CapturedAt  string `json:"capturedAt"`
}

type limits struct {
	MaxResourceBytes int64 `json:"maxResourceBytes"`
	MaxTotalBytes    int64 `json:"maxTotalBytes"`
	MaxResources     int   `json:"maxResources"`
	MaxConcurrent    int   `json:"maxConcurrent"`
}

type stats struct {
	Captured   int   `json:"captured"`
	Ignored    int64 `json:"ignored"`
	Rejected   int64 `json:"rejected"`
	TotalBytes int64 `json:"totalBytes"`
}

type service struct {
	upstream      *url.URL
	token         string
	dataAuthority string
	dataOrigin    string
	storeDir      string
	maxResource   int64
	maxTotal      int64
	maxResources  int
	maxConcurrent int
	timeout       time.Duration
	transport     *http.Transport
	client        *http.Client
	sem           chan struct{}
	mu            sync.Mutex
	resources     []resource
	byID          map[string]resource
	totalBytes    int64
	ignored       atomic.Int64
	rejected      atomic.Int64
	shutdownCh    chan struct{}
	closeOnce     sync.Once
}

type running struct {
	svc         *service
	controlSrv  *http.Server
	dataSrv     *http.Server
	controlLn   net.Listener
	dataLn      net.Listener
	controlPort int
	dataPort    int
}

func main() {
	showVersion := flag.Bool("version", false, "print version")
	enable := flag.Bool("enable", false, "explicitly enable loopback capture (required)")
	upstream := flag.String("upstream", "", "fixed loopback http:// upstream origin, e.g. http://127.0.0.1:9000")
	controlPort := flag.Int("control-port", 0, "loopback control port (0 = random)")
	dataPort := flag.Int("data-port", 0, "loopback data proxy port (0 = random)")
	maxResource := flag.Int64("max-resource-bytes", 8<<20, "max captured response bytes")
	maxTotal := flag.Int64("max-total-bytes", 32<<20, "max total captured bytes")
	maxResources := flag.Int("max-resources", 64, "max captured resources")
	maxConcurrent := flag.Int("max-concurrent", 4, "max concurrent proxied requests")
	upstreamTimeout := flag.Duration("upstream-timeout", 10*time.Second, "upstream request timeout")
	flag.Parse()

	if *showVersion {
		fmt.Println(version)
		return
	}

	cfg := config{
		enable:          *enable,
		upstream:        *upstream,
		controlPort:     *controlPort,
		dataPort:        *dataPort,
		token:           os.Getenv("LITCHI_CAPTURE_TOKEN"),
		maxResource:     *maxResource,
		maxTotal:        *maxTotal,
		maxResources:    *maxResources,
		maxConcurrent:   *maxConcurrent,
		upstreamTimeout: *upstreamTimeout,
	}
	if err := validateConfig(cfg); err != nil {
		writeError("invalid_config", err)
		os.Exit(2)
	}
	r, err := startService(cfg)
	if err != nil {
		writeError("start_failed", err)
		os.Exit(2)
	}
	ready := map[string]any{
		"event":       "ready",
		"service":     serviceName,
		"version":     version,
		"stage":       stage,
		"pid":         os.Getpid(),
		"controlHost": "127.0.0.1",
		"controlPort": r.controlPort,
		"dataHost":    "127.0.0.1",
		"dataPort":    r.dataPort,
		"upstream":    r.svc.upstream.String(),
		"storeDir":    r.svc.storeDir,
	}
	if err := json.NewEncoder(os.Stdout).Encode(ready); err != nil {
		_ = r.shutdown()
		os.Exit(1)
	}

	sigCh := make(chan os.Signal, 1)
	signal.Notify(sigCh, syscall.SIGINT, syscall.SIGTERM)
	select {
	case <-r.svc.shutdownCh:
	case <-sigCh:
	}
	if err := r.shutdown(); err != nil {
		writeError("shutdown_failed", err)
		os.Exit(1)
	}
}

func writeError(code string, err error) {
	payload := map[string]any{
		"ok": false,
		"error": map[string]string{
			"code":    code,
			"message": err.Error(),
		},
	}
	_ = json.NewEncoder(os.Stderr).Encode(payload)
}

func validateConfig(cfg config) error {
	if !cfg.enable {
		return errors.New("capture disabled: pass --enable with an explicit loopback --upstream")
	}
	if _, err := parseUpstream(cfg.upstream); err != nil {
		return err
	}
	if len(cfg.token) < minTokenLen {
		return fmt.Errorf("session token missing or shorter than %d characters (set LITCHI_CAPTURE_TOKEN)", minTokenLen)
	}
	if cfg.controlPort < 0 || cfg.controlPort > 65535 || cfg.dataPort < 0 || cfg.dataPort > 65535 {
		return errors.New("ports must be within 0..65535")
	}
	if cfg.maxResource <= 0 || cfg.maxResource > hardMaxBytes {
		return fmt.Errorf("max-resource-bytes must be within 1..%d", hardMaxBytes)
	}
	if cfg.maxTotal <= 0 || cfg.maxTotal > hardMaxTotal {
		return fmt.Errorf("max-total-bytes must be within 1..%d", hardMaxTotal)
	}
	if cfg.maxResources <= 0 || cfg.maxResources > hardMaxRes {
		return fmt.Errorf("max-resources must be within 1..%d", hardMaxRes)
	}
	if cfg.maxConcurrent <= 0 || cfg.maxConcurrent > hardMaxConc {
		return fmt.Errorf("max-concurrent must be within 1..%d", hardMaxConc)
	}
	if cfg.upstreamTimeout <= 0 || cfg.upstreamTimeout > hardMaxWait {
		return fmt.Errorf("upstream-timeout must be within 1ms..%s", hardMaxWait)
	}
	return nil
}

func parseUpstream(raw string) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "http" || u.Host == "" {
		return nil, errors.New("upstream must be an explicit http:// loopback URL with a port")
	}
	if u.User != nil {
		return nil, errors.New("upstream must not contain credentials")
	}
	if (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" {
		return nil, errors.New("upstream must be a loopback origin without path, query, or fragment")
	}
	if u.Port() == "" {
		return nil, errors.New("upstream must include an explicit port")
	}
	if _, err := strconv.Atoi(u.Port()); err != nil {
		return nil, errors.New("upstream port is invalid")
	}
	host := u.Hostname()
	if host != "localhost" {
		ip := net.ParseIP(host)
		if ip == nil || !ip.IsLoopback() {
			return nil, errors.New("upstream host must be loopback (127.0.0.1, ::1, or localhost)")
		}
	}
	return &url.URL{Scheme: "http", Host: u.Host}, nil
}

func newService(cfg config, upstream *url.URL) (*service, error) {
	storeDir, err := os.MkdirTemp("", "litchi-capture-*")
	if err != nil {
		return nil, fmt.Errorf("create capture store: %w", err)
	}
	transport := &http.Transport{
		Proxy:                 nil,
		DialContext:           (&net.Dialer{Timeout: 3 * time.Second, KeepAlive: 30 * time.Second}).DialContext,
		ResponseHeaderTimeout: cfg.upstreamTimeout,
		MaxIdleConns:          8,
		IdleConnTimeout:       30 * time.Second,
		DisableCompression:    true,
	}
	return &service{
		upstream:      upstream,
		token:         cfg.token,
		storeDir:      storeDir,
		maxResource:   cfg.maxResource,
		maxTotal:      cfg.maxTotal,
		maxResources:  cfg.maxResources,
		maxConcurrent: cfg.maxConcurrent,
		timeout:       cfg.upstreamTimeout,
		transport:     transport,
		client: &http.Client{
			Transport: transport,
			Timeout:   cfg.upstreamTimeout,
			CheckRedirect: func(*http.Request, []*http.Request) error {
				return http.ErrUseLastResponse
			},
		},
		sem:        make(chan struct{}, cfg.maxConcurrent),
		byID:       make(map[string]resource),
		shutdownCh: make(chan struct{}, 1),
	}, nil
}

func startService(cfg config) (*running, error) {
	upstream, err := parseUpstream(cfg.upstream)
	if err != nil {
		return nil, err
	}
	svc, err := newService(cfg, upstream)
	if err != nil {
		return nil, err
	}
	controlLn, err := net.Listen("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(cfg.controlPort)))
	if err != nil {
		svc.close()
		return nil, fmt.Errorf("listen control loopback: %w", err)
	}
	dataLn, err := net.Listen("tcp", net.JoinHostPort("127.0.0.1", strconv.Itoa(cfg.dataPort)))
	if err != nil {
		_ = controlLn.Close()
		svc.close()
		return nil, fmt.Errorf("listen data loopback: %w", err)
	}
	r := &running{
		svc:         svc,
		controlLn:   controlLn,
		dataLn:      dataLn,
		controlPort: controlLn.Addr().(*net.TCPAddr).Port,
		dataPort:    dataLn.Addr().(*net.TCPAddr).Port,
	}
	svc.dataAuthority = fmt.Sprintf("127.0.0.1:%d", r.dataPort)
	svc.dataOrigin = "http://" + svc.dataAuthority
	r.controlSrv = &http.Server{
		Handler:           r.controlMux(),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       30 * time.Second,
	}
	r.dataSrv = &http.Server{
		Handler:           http.HandlerFunc(svc.handleData),
		ReadHeaderTimeout: 5 * time.Second,
		ReadTimeout:       10 * time.Second,
		WriteTimeout:      30 * time.Second,
		IdleTimeout:       30 * time.Second,
	}
	go func() { _ = r.controlSrv.Serve(controlLn) }()
	go func() { _ = r.dataSrv.Serve(dataLn) }()
	return r, nil
}

func (r *running) shutdown() error {
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	errControl := r.controlSrv.Shutdown(ctx)
	errData := r.dataSrv.Shutdown(ctx)
	r.svc.close()
	return errors.Join(errControl, errData)
}

func (s *service) close() {
	s.closeOnce.Do(func() {
		s.transport.CloseIdleConnections()
		_ = os.RemoveAll(s.storeDir)
	})
}

func (r *running) controlMux() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", r.handleHealth)
	mux.HandleFunc("GET /api/resources", r.handleList)
	mux.HandleFunc("GET /api/resources/{id}", r.handleResource)
	mux.HandleFunc("GET /api/resources/{id}/content", r.handleContent)
	mux.HandleFunc("POST /api/shutdown", r.handleShutdown)
	return http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		got := req.Header.Get("Authorization")
		want := "Bearer " + r.svc.token
		if subtle.ConstantTimeCompare([]byte(got), []byte(want)) != 1 {
			writeJSON(w, http.StatusUnauthorized, map[string]any{
				"ok":    false,
				"error": map[string]string{"code": "unauthorized", "message": "invalid or missing session token"},
			})
			return
		}
		mux.ServeHTTP(w, req)
	})
}

func (r *running) handleHealth(w http.ResponseWriter, _ *http.Request) {
	list, st, lim := r.svc.snapshot()
	writeJSON(w, http.StatusOK, map[string]any{
		"ok":        true,
		"service":   serviceName,
		"version":   version,
		"stage":     stage,
		"enabled":   true,
		"upstream":  r.svc.upstream.String(),
		"resources": len(list),
		"stats":     st,
		"limits":    lim,
	})
}

func (r *running) handleList(w http.ResponseWriter, _ *http.Request) {
	list, st, lim := r.svc.snapshot()
	writeJSON(w, http.StatusOK, map[string]any{
		"resources": list,
		"stats":     st,
		"limits":    lim,
	})
}

func (r *running) handleResource(w http.ResponseWriter, req *http.Request) {
	rec, ok := r.svc.lookup(req.PathValue("id"))
	if !ok {
		writeJSON(w, http.StatusNotFound, map[string]any{
			"ok":    false,
			"error": map[string]string{"code": "not_found", "message": "resource not found"},
		})
		return
	}
	writeJSON(w, http.StatusOK, rec)
}

func (r *running) handleContent(w http.ResponseWriter, req *http.Request) {
	rec, ok := r.svc.lookup(req.PathValue("id"))
	if !ok {
		writeJSON(w, http.StatusNotFound, map[string]any{
			"ok":    false,
			"error": map[string]string{"code": "not_found", "message": "resource not found"},
		})
		return
	}
	data, err := os.ReadFile(filepath.Join(r.svc.storeDir, rec.ID+".bin"))
	if err != nil {
		writeJSON(w, http.StatusInternalServerError, map[string]any{
			"ok":    false,
			"error": map[string]string{"code": "store_unavailable", "message": "captured resource content is unavailable"},
		})
		return
	}
	if rec.ContentType != "" {
		w.Header().Set("Content-Type", rec.ContentType)
	}
	w.Header().Set("Content-Length", strconv.Itoa(len(data)))
	_, _ = w.Write(data)
}

func (r *running) handleShutdown(w http.ResponseWriter, _ *http.Request) {
	writeJSON(w, http.StatusOK, map[string]any{"ok": true, "stopping": true})
	select {
	case r.svc.shutdownCh <- struct{}{}:
	default:
	}
}

func (s *service) snapshot() ([]resource, stats, limits) {
	s.mu.Lock()
	defer s.mu.Unlock()
	list := append([]resource(nil), s.resources...)
	if list == nil {
		list = []resource{}
	}
	st := stats{
		Captured:   len(s.resources),
		Ignored:    s.ignored.Load(),
		Rejected:   s.rejected.Load(),
		TotalBytes: s.totalBytes,
	}
	lim := limits{
		MaxResourceBytes: s.maxResource,
		MaxTotalBytes:    s.maxTotal,
		MaxResources:     s.maxResources,
		MaxConcurrent:    s.maxConcurrent,
	}
	return list, st, lim
}

func (s *service) lookup(id string) (resource, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	rec, ok := s.byID[id]
	return rec, ok
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}

func writeProxyError(w http.ResponseWriter, status int, code, message string) {
	writeJSON(w, status, map[string]any{
		"ok":    false,
		"error": map[string]string{"code": code, "message": message},
	})
}

func classifyContentType(value string) string {
	mediaType, _, err := mime.ParseMediaType(value)
	if err != nil {
		mediaType = strings.TrimSpace(strings.Split(value, ";")[0])
	}
	switch mediaType = strings.ToLower(mediaType); {
	case strings.HasPrefix(mediaType, "video/"):
		return "video"
	case strings.HasPrefix(mediaType, "audio/"):
		return "audio"
	case strings.HasPrefix(mediaType, "image/"):
		return "image"
	case mediaType == "application/vnd.apple.mpegurl",
		mediaType == "application/x-mpegurl",
		mediaType == "audio/mpegurl",
		mediaType == "audio/x-mpegurl":
		return "playlist"
	default:
		return "other"
	}
}

func sameAuthority(a, b string) bool {
	ah, ap, errA := net.SplitHostPort(a)
	bh, bp, errB := net.SplitHostPort(b)
	if errA != nil || errB != nil {
		return false
	}
	return strings.EqualFold(ah, bh) && ap == bp
}

func safePath(p string) bool {
	if p == "" || !strings.HasPrefix(p, "/") {
		return false
	}
	if strings.ContainsRune(p, 0) || strings.Contains(p, "\\") {
		return false
	}
	for _, seg := range strings.Split(p, "/") {
		if seg == "." || seg == ".." {
			return false
		}
	}
	return true
}

func randomID() (string, error) {
	buf := make([]byte, 8)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return hex.EncodeToString(buf), nil
}

var errStoreFull = errors.New("capture store limit reached")

func (s *service) capture(pathName, kind, contentType string, body []byte) (resource, error) {
	sum := sha256.Sum256(body)
	s.mu.Lock()
	defer s.mu.Unlock()
	if len(s.resources) >= s.maxResources || s.totalBytes+int64(len(body)) > s.maxTotal {
		s.rejected.Add(1)
		return resource{}, errStoreFull
	}
	id, err := randomID()
	if err != nil {
		s.rejected.Add(1)
		return resource{}, errors.New("capture_id_failed")
	}
	if _, exists := s.byID[id]; exists {
		s.rejected.Add(1)
		return resource{}, errors.New("capture_id_failed")
	}
	if err := os.WriteFile(filepath.Join(s.storeDir, id+".bin"), body, 0o600); err != nil {
		s.rejected.Add(1)
		return resource{}, errors.New("capture_store_failed")
	}
	rec := resource{
		ID:          id,
		Path:        pathName,
		Kind:        kind,
		ContentType: contentType,
		SizeBytes:   len(body),
		SHA256:      hex.EncodeToString(sum[:]),
		CapturedAt:  time.Now().UTC().Format(time.RFC3339),
	}
	s.resources = append(s.resources, rec)
	s.byID[id] = rec
	s.totalBytes += int64(len(body))
	return rec, nil
}

func (s *service) dataAuthorized(r *http.Request) bool {
	got := r.Header.Get("Authorization")
	want := "Bearer " + s.token
	return subtle.ConstantTimeCompare([]byte(got), []byte(want)) == 1
}

func (s *service) dataHostAllowed(host string) bool {
	if host == "" {
		return false
	}
	return strings.EqualFold(host, s.dataAuthority) || strings.EqualFold(host, s.upstream.Host)
}

func (s *service) dataOriginAllowed(origin string) bool {
	return origin == "" || strings.EqualFold(origin, s.dataOrigin)
}

func (s *service) handleData(w http.ResponseWriter, r *http.Request) {
	if !s.dataAuthorized(r) {
		writeProxyError(w, http.StatusUnauthorized, "unauthorized", "invalid or missing session token")
		return
	}
	if r.Method != http.MethodGet {
		writeProxyError(w, http.StatusMethodNotAllowed, "method_not_allowed", "only GET requests are supported")
		return
	}
	if r.URL.IsAbs() && !sameAuthority(r.URL.Host, s.upstream.Host) {
		writeProxyError(w, http.StatusForbidden, "target_not_allowed", "only the configured upstream is allowed")
		return
	}
	if !s.dataHostAllowed(r.Host) {
		writeProxyError(w, http.StatusForbidden, "host_not_allowed", "Host header must be the loopback data or configured upstream authority")
		return
	}
	if !s.dataOriginAllowed(r.Header.Get("Origin")) {
		writeProxyError(w, http.StatusForbidden, "origin_not_allowed", "cross-origin requests are not allowed")
		return
	}
	if len(r.URL.Path) > maxPathLen || len(r.URL.RawQuery) > maxQueryLen {
		writeProxyError(w, http.StatusRequestURITooLong, "request_too_large", "request path or query exceeds limits")
		return
	}
	if !safePath(r.URL.Path) {
		writeProxyError(w, http.StatusForbidden, "path_not_allowed", "request path is not allowed")
		return
	}
	select {
	case s.sem <- struct{}{}:
		defer func() { <-s.sem }()
	default:
		s.rejected.Add(1)
		writeProxyError(w, http.StatusServiceUnavailable, "busy", "capture concurrency limit reached")
		return
	}

	target := &url.URL{
		Scheme:   s.upstream.Scheme,
		Host:     s.upstream.Host,
		Path:     r.URL.Path,
		RawPath:  r.URL.RawPath,
		RawQuery: r.URL.RawQuery,
	}
	ctx, cancel := context.WithTimeout(r.Context(), s.timeout)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, target.String(), nil)
	if err != nil {
		writeProxyError(w, http.StatusBadGateway, "upstream_error", "upstream request is invalid")
		return
	}
	req.Header.Set("User-Agent", serviceName+"/"+version)
	resp, err := s.client.Do(req)
	if err != nil {
		writeProxyError(w, http.StatusBadGateway, "upstream_error", "upstream request failed")
		return
	}
	defer resp.Body.Close()

	body, err := io.ReadAll(io.LimitReader(resp.Body, s.maxResource+1))
	if err != nil {
		writeProxyError(w, http.StatusBadGateway, "upstream_read_failed", "reading upstream response failed")
		return
	}
	if int64(len(body)) > s.maxResource {
		s.rejected.Add(1)
		writeProxyError(w, http.StatusRequestEntityTooLarge, "resource_too_large", "response exceeds capture size limit")
		return
	}
	contentType := resp.Header.Get("Content-Type")
	if contentType != "" {
		w.Header().Set("Content-Type", contentType)
	}
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		s.rejected.Add(1)
		w.Header().Set("X-Litchi-Capture", "ignored")
		w.Header().Set("Content-Length", strconv.Itoa(len(body)))
		w.WriteHeader(resp.StatusCode)
		_, _ = w.Write(body)
		return
	}
	kind := classifyContentType(contentType)
	if kind == "other" {
		s.ignored.Add(1)
		w.Header().Set("X-Litchi-Capture", "ignored")
		w.Header().Set("Content-Length", strconv.Itoa(len(body)))
		w.WriteHeader(resp.StatusCode)
		_, _ = w.Write(body)
		return
	}
	rec, err := s.capture(r.URL.Path, kind, contentType, body)
	if err != nil {
		status := http.StatusInternalServerError
		if errors.Is(err, errStoreFull) {
			status = http.StatusTooManyRequests
		}
		writeProxyError(w, status, "capture_failed", err.Error())
		return
	}
	w.Header().Set("X-Litchi-Capture", "captured")
	w.Header().Set("X-Litchi-Resource-Id", rec.ID)
	w.Header().Set("Content-Length", strconv.Itoa(len(body)))
	w.WriteHeader(resp.StatusCode)
	_, _ = w.Write(body)
}
