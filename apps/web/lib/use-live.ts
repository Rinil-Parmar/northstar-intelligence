import { type QueryKey, useQuery, type UseQueryOptions } from "@tanstack/react-query";

// For approvals and stop switches. useQuery shows the copy in memory while it checks for a newer one, which
// would be wrong here: "nothing is waiting" or "active" must come from a check made since this page opened.
// So there is no data until that check answers, and none after a check fails.
export function useLive<T, K extends QueryKey>(options: UseQueryOptions<T, Error, T, K>) {
  const q = useQuery({ ...options, staleTime: 0, gcTime: 0 });
  const checked = q.isFetchedAfterMount;
  return {
    data: checked && !q.isError ? q.data : undefined,
    isPending: !checked,
    isError: checked && q.isError,
    error: checked ? q.error : null,
    isSuccess: checked && q.isSuccess,
  };
}
