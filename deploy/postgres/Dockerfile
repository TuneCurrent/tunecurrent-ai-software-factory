# Retain the exact Day 6 Alpine server, entrypoint, ownership and PGDATA.
FROM postgres:17-alpine@sha256:84962f84a57fd2e6333de040999ad81cb6497e10bbf428579955fec06c5db325 AS base
FROM base AS builder
RUN apk add --no-cache build-base
ADD --checksum=sha256:69f4019389af05dc1c9548deb8628e62878e6e207c03907f2b8af2016472cdaa https://codeload.github.com/pgvector/pgvector/tar.gz/refs/tags/v0.8.2 /tmp/vector.tar.gz
RUN tar -xzf /tmp/vector.tar.gz -C /tmp && cd /tmp/pgvector-0.8.2 \
    && make -j2 OPTFLAGS="" with_llvm=no \
    && make install with_llvm=no DESTDIR=/extension
FROM base
COPY --from=builder /extension/ /
