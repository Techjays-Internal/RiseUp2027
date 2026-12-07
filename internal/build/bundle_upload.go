package build

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"strings"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

// WorkdirMarker is a file at the bundle root naming the compose directory (when it is not the root):
// the ec2-compose-host bootstrap runs compose there when compose_workdir is left at ".".
const WorkdirMarker = ".infra-pilot-compose-dir"

// BundleKey is the S3 key of a bundle: bundles/<app>/<env>/<first 16 hex of the SHA-256>.tar.gz.
func BundleKey(s *spec.Spec, sha string) string {
	return fmt.Sprintf("bundles/%s/%s/%s.tar.gz", s.App, s.Environment, sha[:16])
}

// PackBundle builds the source bundle of a compose-host app into path (mode 0600) and returns its
// layout, SHA-256 and S3 key. Nothing is uploaded.
func (b *Builder) PackBundle(s *spec.Spec, composeFiles []string, path string) (*Bundle, error) {
	root, includes, workdir, err := BundleLayout(b.RepoDir, composeFiles)
	if err != nil {
		return nil, fmt.Errorf("source bundle: %w", err)
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600) // #nosec G304 -- run directory artefact
	if err != nil {
		return nil, err
	}
	defer f.Close()
	h := sha256.New()
	files, size, excluded, err := WriteBundle(io.MultiWriter(f, h), root, includes, workdir, b.MaxBundleBytes)
	if err != nil {
		_ = os.Remove(path)
		return nil, fmt.Errorf("source bundle: %w", err)
	}
	if err := f.Close(); err != nil {
		return nil, err
	}
	sum := hex.EncodeToString(h.Sum(nil))
	fmt.Fprintf(b.log(), "==> source bundle: %d files, %d bytes, sha256 %s (root %s, includes %v)\n", files, size, sum, root, includes)
	return &Bundle{Root: root, Includes: includes, Workdir: workdir, SHA256: sum, Files: files, Bytes: size,
		Key: BundleKey(s, sum), Path: path, Excluded: excluded}, nil
}

// BucketExists reports whether bucket exists and is reachable.
func (b *Builder) BucketExists(ctx context.Context, bucket string) bool {
	_, err := b.aws(ctx, "s3api", "head-bucket", "--bucket", bucket)
	return err == nil
}

// UploadBundle uploads the bundle file to bucket at bd.Key, skipped when the object already exists
// (the key is content-addressed). The local file is removed once the object is in the bucket.
func (b *Builder) UploadBundle(ctx context.Context, bd *Bundle, bucket string) error {
	if bucket == "" {
		return errors.New("source bundle: the bundle bucket is unknown")
	}
	bd.Bucket = bucket
	if _, err := b.aws(ctx, "s3api", "head-object", "--bucket", bucket, "--key", bd.Key); err == nil {
		bd.Uploaded, bd.Existed = true, true
		_ = os.Remove(bd.Path)
		return nil
	}
	if _, err := os.Stat(bd.Path); err != nil {
		return fmt.Errorf("source bundle: %w (run the deploy again to rebuild it)", err)
	}
	if _, err := b.run(ctx, execx.Cmd{Name: "aws", Args: []string{"s3", "cp", bd.Path, "s3://" + bucket + "/" + bd.Key,
		"--only-show-errors", "--region", b.Cfg.Targets.AWS.Region}, Env: config.AWSCLIRetryEnv(b.Env), Timeout: 20 * time.Minute, Log: b.Log}); err != nil {
		return fmt.Errorf("source bundle upload: %w", err)
	}
	bd.Uploaded = true
	_ = os.Remove(bd.Path)
	return nil
}

// BundleBucketFromPlan returns the bucket the plan passes to the ec2-compose-host module as
// bundle_bucket: a literal, or the bucket of the module it references (module.<label>.bucket_name),
// read from the plan's planned values.
func BundleBucketFromPlan(planJSON []byte) (string, error) {
	var pj struct {
		PlannedValues struct {
			RootModule planModule `json:"root_module"`
		} `json:"planned_values"`
		Configuration struct {
			RootModule struct {
				ModuleCalls map[string]struct {
					Source      string `json:"source"`
					Expressions map[string]struct {
						ConstantValue any      `json:"constant_value"`
						References    []string `json:"references"`
					} `json:"expressions"`
				} `json:"module_calls"`
			} `json:"root_module"`
		} `json:"configuration"`
	}
	if err := json.Unmarshal(planJSON, &pj); err != nil {
		return "", fmt.Errorf("plan JSON: %w", err)
	}
	for _, call := range pj.Configuration.RootModule.ModuleCalls {
		if !strings.HasSuffix(strings.TrimRight(call.Source, "/"), "ec2-compose-host") {
			continue
		}
		e, ok := call.Expressions["bundle_bucket"]
		if !ok {
			return "", errors.New("the ec2-compose-host module has no bundle_bucket input")
		}
		if v, ok := e.ConstantValue.(string); ok && v != "" {
			return v, nil
		}
		for _, ref := range e.References {
			parts := strings.Split(ref, ".")
			if len(parts) < 2 || parts[0] != "module" {
				continue
			}
			if name := pj.PlannedValues.RootModule.bucketIn("module." + parts[1]); name != "" {
				return name, nil
			}
		}
		return "", errors.New("cannot resolve the bundle bucket from the plan (bundle_bucket must be a literal or module.<s3-bucket>.bucket_name)")
	}
	return "", errors.New("the plan has no ec2-compose-host module")
}

type planModule struct {
	Address   string `json:"address"`
	Resources []struct {
		Type   string         `json:"type"`
		Values map[string]any `json:"values"`
	} `json:"resources"`
	ChildModules []planModule `json:"child_modules"`
}

// bucketIn returns the aws_s3_bucket name in the module at address (empty when unknown).
func (m planModule) bucketIn(address string) string {
	if m.Address == address {
		for _, r := range m.Resources {
			if r.Type == "aws_s3_bucket" {
				if name, ok := r.Values["bucket"].(string); ok {
					return name
				}
			}
		}
		return ""
	}
	for _, c := range m.ChildModules {
		if name := c.bucketIn(address); name != "" {
			return name
		}
	}
	return ""
}
