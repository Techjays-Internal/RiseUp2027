package build

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"

	"infra-pilot/internal/spec"
)

// FilePath is where a service's mounted file is copied, relative to the Terraform directory.
// The generated main.tf reads it with file("${path.module}/<FilePath>").
func FilePath(service, containerPath string) string {
	return filepath.ToSlash(filepath.Join("files", service, filepath.Base(containerPath)))
}

// WriteFiles copies every service's `files` from the repository next to the Terraform, so the
// configuration is applied from reviewed, versioned content. nginx configurations for Kubernetes
// are adapted to the cluster (see AdaptNginx).
func WriteFiles(repo, tfDir string, s *spec.Spec) error {
	names := map[string]bool{}
	for _, sv := range s.Services {
		names[sv.Name] = true
	}
	for _, d := range s.Datastores {
		names[d.Name] = true
	}
	for _, sv := range s.Services {
		for _, f := range sv.Files {
			src, err := repoFile(repo, f.Source)
			if err != nil {
				return fmt.Errorf("service %s: file %s: %w", sv.Name, f.Source, err)
			}
			b, err := os.ReadFile(src) // #nosec G304 -- regular file inside the repository (resolved by repoFile)
			if err != nil {
				return fmt.Errorf("service %s: file %s: %w", sv.Name, f.Source, err)
			}
			content := string(b)
			if isNginx(content) {
				switch rt := s.EffectiveRuntime(sv); {
				case rt == "kubernetes":
					content = AdaptNginx(replaceHostUpstream(content, s, ""), names, "default")
				case rt == "serverless-container" && s.Target.Cloud == "aws":
					content = AdaptNginxECS(replaceHostUpstream(content, s, "."+s.App+".local"), names, s.App)
				}
			}
			dst := filepath.Join(tfDir, FilePath(sv.Name, f.Path))
			if err := os.MkdirAll(filepath.Dir(dst), 0o755); err != nil { // #nosec G301 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
				return err
			}
			if err := os.WriteFile(dst, []byte(content), 0o644); err != nil { // #nosec G306 G703 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate); dst is terraform/files/<service>/<base name>, service validated by spec (dnsName)
				return err
			}
		}
	}
	return nil
}

// repoFile joins rel to root and returns the resolved path when it is a regular file that stays
// inside root after symbolic links are resolved: a repository cannot make infra-pilot read, stage or
// send to the model a file outside it (for example a symlink to ~/.aws/credentials).
func repoFile(root, rel string) (string, error) {
	realRoot, err := filepath.EvalSymlinks(root)
	if err != nil {
		return "", err
	}
	real, err := filepath.EvalSymlinks(filepath.Join(root, rel))
	if err != nil {
		return "", err
	}
	r, err := filepath.Rel(realRoot, real)
	if err != nil || r == ".." || strings.HasPrefix(r, ".."+string(filepath.Separator)) || filepath.IsAbs(r) {
		return "", fmt.Errorf("%s resolves outside the repository", rel)
	}
	st, err := os.Stat(real)
	if err != nil {
		return "", err
	}
	if !st.Mode().IsRegular() {
		return "", fmt.Errorf("%s is not a regular file", rel)
	}
	return real, nil
}

func isNginx(c string) bool {
	return strings.Contains(c, "server {") || strings.Contains(c, "proxy_pass") || strings.Contains(c, "location ")
}

var (
	// Docker's embedded DNS (compose) does not exist in Kubernetes.
	dockerResolver = regexp.MustCompile(`resolver\s+127\.0\.0\.11\b[^;]*;`)
	// set $upstream_x <host>;  (variable upstreams are resolved by nginx's resolver, which
	// ignores the resolv.conf search domains: the name must be fully qualified).
	setHost = regexp.MustCompile(`(set\s+\$\w+\s+)"?([a-z0-9][a-z0-9-]*)"?(\s*;)`)
)

// AdaptNginxECS rewrites a compose-style nginx configuration for ECS: Docker's resolver becomes
// the Amazon-provided VPC DNS and variable upstream hosts become Cloud Map names (<service>.<app>.local).
func AdaptNginxECS(c string, services map[string]bool, app string) string {
	c = dockerResolver.ReplaceAllLiteralString(c, "resolver 169.254.169.253 valid=10s ipv6=off;")
	return setHost.ReplaceAllStringFunc(c, func(m string) string {
		p := setHost.FindStringSubmatch(m)
		if !services[p[2]] {
			return m
		}
		return p[1] + p[2] + "." + app + ".local" + p[3]
	})
}

// AdaptNginx rewrites a compose-style nginx configuration for Kubernetes: Docker's resolver
// becomes the cluster DNS (filled from /etc/resolv.conf by the official nginx image when
// NGINX_ENTRYPOINT_LOCAL_RESOLVERS is set and the file is mounted under /etc/nginx/templates/),
// and variable upstream hosts naming a known service become Service FQDNs.
func AdaptNginx(c string, services map[string]bool, namespace string) string {
	c = dockerResolver.ReplaceAllLiteralString(c, "resolver ${NGINX_LOCAL_RESOLVERS} valid=10s ipv6=off;")
	return setHost.ReplaceAllStringFunc(c, func(m string) string {
		p := setHost.FindStringSubmatch(m)
		if !services[p[2]] {
			return m
		}
		return p[1] + p[2] + "." + namespace + ".svc.cluster.local" + p[3]
	})
}

var (
	hostUpstream  = regexp.MustCompile(`host\.docker\.internal:(\d+)`)
	lastLocation  = regexp.MustCompile(`location\s+[=~^]*\s*/([A-Za-z0-9_-]+)`)
	hostProxyPass = regexp.MustCompile(`proxy_pass(\s+)(https?://)host\.docker\.internal:(\d+)\s*;`)
)

// replaceHostUpstream points compose's host.docker.internal:<port> (a server on the developer's
// machine) at the deployed service listening on that port; when several do, the one named by
// the enclosing location (/docs/ -> docs). Otherwise the upstream becomes a variable, so nginx
// still starts (it refuses to start on an unresolvable static upstream) and the request fails over.
func replaceHostUpstream(c string, s *spec.Spec, suffix string) string {
	var b strings.Builder
	last := 0
	picked := map[string]bool{}
	for _, m := range hostUpstream.FindAllStringSubmatchIndex(c, -1) {
		port := c[m[2]:m[3]]
		var names []string
		for _, sv := range s.Services {
			if sv.Port != 0 && fmt.Sprint(sv.Port) == port {
				names = append(names, sv.Name)
			}
		}
		pick := ""
		if len(names) == 1 {
			pick = names[0]
		} else if locs := lastLocation.FindAllStringSubmatch(c[:m[0]], -1); len(locs) > 0 {
			for _, n := range names {
				if n == locs[len(locs)-1][1] {
					pick = n
				}
			}
		}
		b.WriteString(c[last:m[0]])
		if pick != "" {
			b.WriteString(pick + suffix + ":" + port)
			picked[pick+suffix+":"+port] = true
		} else {
			b.WriteString(c[m[0]:m[1]])
		}
		last = m[1]
	}
	b.WriteString(c[last:])
	// Anything still pointing at the developer's machine: resolve at request time.
	out := hostProxyPass.ReplaceAllString(b.String(), "set $$host_upstream host.docker.internal;${1}proxy_pass${1}${2}$$host_upstream:${3};")
	// nginx resolves a literal upstream once at start and keeps the IP; tasks and pods get new IPs
	// when replaced. With a resolver in the config, look the service up per request instead.
	if strings.Contains(out, "resolver ") {
		for hp := range picked {
			host, port, _ := strings.Cut(hp, ":")
			v := "$up_" + strings.NewReplacer("-", "_", ".", "_").Replace(strings.SplitN(host, ".", 2)[0])
			out = regexp.MustCompile(`proxy_pass(\s+)(https?://)`+regexp.QuoteMeta(hp)+`\s*;`).
				ReplaceAllString(out, "set "+strings.ReplaceAll(v, "$", "$$")+" "+host+";${1}proxy_pass${1}${2}"+strings.ReplaceAll(v, "$", "$$")+":"+port+";")
		}
	}
	return out
}
