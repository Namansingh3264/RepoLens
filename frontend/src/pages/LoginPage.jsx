import React from 'react';
import { Link } from 'react-router-dom';
import ThemeToggle from '../components/common/ThemeToggle';
import LoginForm from '../components/auth/LoginForm';
import SignupForm from '../components/auth/SignupForm';

export default function AccountPage({ signup = false }) {
  return <div className="lens-page account-page">
    <header className="lens-container nav-inner"><Link to="/" className="wordmark"><img src="/favicon.svg" alt=""/>RepoLens</Link><ThemeToggle/></header>
    <main className="account-card">{signup ? <SignupForm/> : <LoginForm/>}</main>
  </div>;
}
