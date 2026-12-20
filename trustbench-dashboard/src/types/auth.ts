export interface UserProfile {
  user_id: string;
  full_name: string;
  email: string;
  workspace_id: string;
  workspace_name: string;
  role?: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}
